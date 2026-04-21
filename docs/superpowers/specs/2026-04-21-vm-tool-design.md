# Spec — `vm-tool` : utilitaire graphique de gestion des VM (NAS ⇄ local)

**Date** : 2026-04-21
**Auteur** : Julien Talbourdet (hexa-ai) — assisté par Claude
**Statut** : Design validé, prêt pour plan d'implémentation

---

## 1. Contexte et objectif

### 1.1 Contexte

Les salariés d'hexa-ai travaillent sur des VM Windows 11 (automatisme : iSMA, TIA Portal) hébergées localement via **libvirt / Virt-Manager** dans `/var/lib/libvirt/images/`. Le **Synology** partagé (`smb://192.168.60.2/hai-vm/`) sert de bibliothèque centrale :

- **Masters** : disques vierges de référence (partagés, lecture principalement).
- **VM modifiées** : chaque utilisateur peut disposer d'un dossier perso sur le NAS pour archiver ses versions de travail.

La procédure actuelle est 100 % manuelle (terminal + Nautilus + Virt-Manager) et documentée dans `📘 Procédure _ Gestion des VM (Sauvegarde et Restauration NAS).pdf`. Elle est trop technique pour les salariés non-dev et source d'erreurs (mauvais `chown`, fichiers oubliés, écrasement de masters).

### 1.2 Objectif

Fournir un utilitaire Python avec interface graphique qui couvre les trois flux de la procédure :

1. **Sauvegarde** VM locale → NAS.
2. **Restauration** NAS → VM locale, prête à démarrer dans Virt-Manager.
3. **Maintenance** : suppression sélective des `.qcow2` orphelins pour libérer l'espace disque.

L'outil doit être utilisable par un salarié sans connaissance du terminal, robuste face aux pannes réseau (copies de 129 Go), et ne jamais pouvoir détruire un fichier qui n'a pas de sauvegarde vérifiée.

### 1.3 Non-objectifs (YAGNI)

- Support Windows/macOS (Ubuntu uniquement).
- Interface multilingue (français uniquement).
- Gestion de snapshots libvirt.
- Édition avancée de la configuration libvirt (nombre de réseaux, périphériques USB, etc.).
- Planification automatique de sauvegardes.
- Synchronisation bidirectionnelle NAS/local.

---

## 2. Stack technique et contraintes

- **OS cible** : Ubuntu 24.04 LTS (principal), 22.04 LTS (best-effort, sans garantie).
- **Python** : 3.10+ (3.12 sur la cible principale).
- **GUI** : PySide6 (Qt 6, licence LGPL).
- **Virtualisation** : `libvirt-python` pour la lecture/écriture de domaines ; `virt-manager` en sous-processus pour l'assistant de création.
- **Accès NAS SMB** : `gio mount` (GVFS) — le partage devient accessible en `file://` via `/run/user/<uid>/gvfs/`.
- **Credentials NAS** : bibliothèque `keyring` (backend `libsecret` / keyring GNOME).
- **Élévation de privilèges** : `pkexec` (polkit) via un helper root dédié avec chemins whitelistés (voir §8).
- **Logs** : `logging` stdlib, fichier tournant dans `~/.local/state/vm-tool/`.
- **Tests** : `pytest` pour la logique métier (parsing XML, détection orphelins, validation de noms). Pas de tests GUI/E2E automatisés.

---

## 3. Architecture globale

### 3.1 Structure du projet

```
vm-tool/
├── install.sh                     # crée venv, installe deps, dépose .desktop et polkit
├── uninstall.sh                   # supprime tout ce qu'install.sh a posé
├── update.sh                      # git pull + pip install -e . (mise à jour terrain)
├── pyproject.toml
├── requirements.txt
├── polkit/
│   └── com.hexa-ai.vm-tool.policy
├── helper/
│   └── vm-tool-helper             # wrapper root (bash) installé dans /usr/local/libexec/
├── desktop/
│   ├── vm-tool.desktop
│   └── vm-tool.png
├── src/vm_tool/
│   ├── __main__.py
│   ├── app.py                     # QApplication + MainWindow
│   ├── config.py                  # lecture/écriture TOML, défauts, migration
│   ├── logging_setup.py
│   ├── nas/
│   │   ├── mount.py               # gio mount / unmount / detect mount point
│   │   ├── credentials.py         # keyring
│   │   └── listing.py             # listing d'un dossier NAS (nom, taille, mtime)
│   ├── libvirt_ctrl/
│   │   ├── images.py              # liste fichiers dans /var/lib/libvirt/images/
│   │   ├── domains.py             # libvirt: list, lookup, XML, disk refs
│   │   ├── helper.py              # appels pkexec vers vm-tool-helper
│   │   └── virt_manager.py        # lancement de l'assistant virt-manager
│   ├── workers/
│   │   ├── copy.py                # QThread copy chunks + progression + annulation
│   │   └── delete.py              # QThread suppression batch
│   └── ui/
│       ├── main_window.py         # fenêtre principale, onglets, barre de statut
│       ├── restore_tab.py
│       ├── backup_tab.py
│       ├── maintenance_tab.py
│       ├── settings_dialog.py
│       ├── progress_dialog.py     # popup de progression réutilisée
│       └── widgets/               # widgets partagés (disk gauge, nas indicator)
└── tests/
    ├── test_config.py
    ├── test_images.py
    ├── test_domains.py
    ├── test_orphan_detection.py
    └── test_name_validation.py
```

### 3.2 Fenêtre principale

Mono-fenêtre à **trois onglets** : `Restauration` | `Sauvegarde` | `Maintenance`.

- En-tête : nom de l'app, bouton `⚙ Paramètres`, indicateur `● NAS connecté` (vert) / `● NAS déconnecté` (rouge).
- Pied de page (barre de statut) : espace disque local, dernière opération, bouton `Voir les logs`.

### 3.3 Séparation des responsabilités

Chaque module a une frontière nette :

- `nas/*` ne sait rien de libvirt.
- `libvirt_ctrl/*` ne sait rien du NAS.
- `workers/*` ne sait rien de l'UI (communique via signaux Qt).
- `ui/*` orchestre mais ne fait aucune I/O fichier directement.

Les tests unitaires ciblent `nas/listing.py`, `libvirt_ctrl/images.py`, `libvirt_ctrl/domains.py`, `config.py` — c'est-à-dire toute la logique métier pure, sans pkexec ni Qt.

---

## 4. Flux 1 — Restauration (NAS → Local)

### 4.1 UI (onglet Restauration)

1. **Source NAS** : radio-bouton `Masters (commun)` / `Mes VM personnelles`. Sélecteur de chemin en dessous (pré-rempli depuis la config).
2. **Table des fichiers disponibles** (colonnes : nom, taille, date modif) — tri cliquable, filtre texte.
3. **Destination** : champ `Nom de la VM` (pré-rempli à partir du nom de fichier, validation : `[a-zA-Z0-9_-]{1,50}`).
4. **Espace disque** : affichage en temps réel `Espace requis : X Go — Dispo : Y Go ✓ / ⚠`.
5. **Configuration VM** (mode hybride — voir §4.3) : deux états possibles, affichés dynamiquement selon la détection libvirt.
6. Boutons : `Annuler`, `Restaurer ▶`.

### 4.2 Workflow

1. À l'ouverture de l'onglet, vérifier la connexion NAS ; si non montée, ouvrir le dialog credentials puis `gio mount`.
2. Lister les fichiers `.qcow2` du dossier NAS choisi via `os.scandir()` sur le point de montage GVFS.
3. L'utilisateur sélectionne un fichier et saisit/valide le nom de VM.
4. `shutil.disk_usage('/var/lib/libvirt/images')` → contrôle d'espace. Bouton `Restaurer` grisé si insuffisant.
5. Sur clic **Restaurer** :
   - Copier vers `/var/lib/libvirt/images/<nom>.qcow2` en deux temps :
     - Copie en arrière-plan (`QThread`) vers `~/.cache/vm-tool/staging/<nom>.qcow2` par chunks de 64 Mo.
     - `pkexec vm-tool-helper move-to-images <staging>/<nom>.qcow2` → le helper fait `mv` + `chown root:root` + `chmod 600`.
   - Mettre à jour le XML / créer la VM (voir §4.3).
6. Bouton `Annuler` pendant la copie : stoppe le `QThread`, supprime le fichier partiel dans le staging.

### 4.3 Mode hybride Virt-Manager

À la saisie du nom de VM, interroger libvirt :

```python
try:
    dom = conn.lookupByName(vm_name)
    mode = "restauration_complete"
except libvirt.libvirtError:
    mode = "nouvelle_vm"
```

**Mode `restauration_complete`** : la VM existe déjà côté libvirt.
- Le panneau "Configuration VM" affiche : *"La VM existe déjà dans libvirt. Le disque actuel sera remplacé."*
- Aucun paramètre RAM/CPU à saisir (la config existante est conservée).
- Après copie, si le chemin de disque dans le XML diffère de la destination, mettre à jour le XML (`<source file=...>`) via `conn.defineXML()`.
- Notifier l'utilisateur : *"VM prête. Ouvrir Virt-Manager pour démarrer."*

**Mode `nouvelle_vm`** : aucun domaine libvirt de ce nom.
- Le panneau "Configuration VM" affiche les défauts (RAM 8192 Mo, CPU 4) modifiables.
- Après copie, la VM est **définie directement via `virt-install`** en sous-processus, avec tous les paramètres (nom, chemin disque, RAM, CPU, OS variant `win11`, import d'image existante). L'utilisateur n'a rien à saisir.
- En cas d'échec de `virt-install` (cas improbable : binaire absent, OS variant inconnu, conflit de nom…), fallback : ouvrir `virt-manager --show-domain-creator` et afficher une popup récapitulative (chemin disque + RAM + CPU) avec un bouton `Copier les valeurs` pour que l'utilisateur finalise manuellement l'assistant.

### 4.4 Gestion d'erreur

| Cas | Comportement |
|-----|--------------|
| Espace disque insuffisant | Bouton `Restaurer` grisé, label explicite |
| NAS déconnecté pendant la copie | Popup *Réessayer* / *Annuler* ; fichier staging conservé pour reprise |
| Nom de VM déjà pris dans `/var/lib/libvirt/images/` (mais pas défini libvirt) | Popup *Écraser* / *Renommer* / *Annuler* |
| `pkexec` refusé | Toast "Opération annulée" + fichier staging conservé |
| `virt-install` échoue | Bascule auto sur l'assistant `virt-manager` + popup récap |

---

## 5. Flux 2 — Sauvegarde (Local → NAS)

### 5.1 UI (onglet Sauvegarde)

1. **Table des VM définies dans libvirt** (colonnes : sélection radio, nom, état, taille du disque principal). Sélection d'**une seule VM** à la fois (pas de sauvegarde batch en v1). Les VM `running` / `paused` apparaissent grisées et non sélectionnables avec tooltip *"Éteindre la VM avant de la sauvegarder"*.
2. **Destination NAS** : radio `Masters (commun)` / `Mes VM personnelles`. Défaut = `Mes VM personnelles` (sécurité).
3. Champ `Nom du fichier` : pré-rempli avec versioning auto-incrémenté (§5.3).
4. Label d'alerte si un fichier du même nom existe déjà.
5. Boutons : `Annuler`, `Sauvegarder ▶`.

### 5.2 Workflow

1. Charger la liste des VM via `conn.listAllDomains()`. Pour chaque VM, trouver le disque principal (`<disk type="file" device="disk">` dans le XML) et sa taille via `os.stat()`.
2. L'utilisateur sélectionne une VM arrêtée.
3. Sur clic **Sauvegarder** :
   - Étape 1 : `pkexec vm-tool-helper copy-from-images <nom>.qcow2 <staging>` → le helper fait `cp` vers `~/.cache/vm-tool/staging/` puis `chown <user>:<user>`.
   - Étape 2 : Copie `QThread` du staging vers le point de montage NAS (chunks 64 Mo, progression).
   - Étape 3 : Suppression du fichier de staging.
4. Pré-checks avant lancement :
   - Espace libre dans `~/.cache` ≥ taille disque.
   - Espace libre sur le NAS ≥ taille disque (via `shutil.disk_usage()` sur le point de montage).
5. Si fichier NAS existant : confirmation avec date de l'ancien fichier.

### 5.3 Versioning auto du nom de fichier

Règle : à partir du nom de la VM sélectionnée (ex: `win11-ISMA`), scanner le dossier NAS de destination pour les fichiers matchant `<nom>-V(\d+)\.qcow2` → proposer `V<max+1>`. Si aucun match, proposer `<nom>-V1.qcow2`. Champ entièrement éditable par l'utilisateur.

### 5.4 Pourquoi le staging local ?

Alternative envisagée : lire directement depuis `/var/lib/libvirt/images/` en élevant les droits via `pkexec` et streamer vers le NAS (une seule copie). Rejeté pour deux raisons :
- **Robustesse** : si le NAS coupe en cours de transfert de 129 Go, le staging permet une reprise sans relancer l'opération root.
- **Fidélité à la procédure manuelle** : copie locale d'abord, puis transfert — exactement ce que fait un salarié aujourd'hui, donc comportement prévisible.

Coût : double écriture SSD. Acceptable (SSD NVMe rapide, opération ponctuelle).

---

## 6. Flux 3 — Maintenance (suppression des orphelins)

### 6.1 Définition

Un fichier `.qcow2` dans `/var/lib/libvirt/images/` est **orphelin** s'il n'est référencé par aucun domaine libvirt (ni actif ni défini inactif).

Détection :

```python
referenced_paths = set()
for dom in conn.listAllDomains():
    xml = ET.fromstring(dom.XMLDesc())
    for src in xml.findall(".//disk[@type='file']/source"):
        referenced_paths.add(src.get("file"))

files_on_disk = {p.path for p in os.scandir("/var/lib/libvirt/images/") if p.name.endswith(".qcow2")}
orphans = files_on_disk - referenced_paths
```

### 6.2 UI (onglet Maintenance)

1. **Jauge d'espace disque** (barre horizontale) avec avertissement si `< seuil` (défaut 20 %).
2. **Table des fichiers** (colonnes : checkbox, nom, taille, date modif, état `✓ Utilisé` / `⚠ ORPHELIN`).
   - Fichiers utilisés : checkbox grisée, non sélectionnables.
   - Fichiers orphelins : checkbox cochée par défaut.
3. Boutons `Tout sélectionner les orphelins` / `Désélectionner`.
4. Label dynamique : `Sélection : N fichiers, X Go à libérer`.
5. **Checkbox de sécurité** : `Avant suppression, vérifier que le fichier existe sur le NAS (même nom, taille ±5 %)` — cochée par défaut.
6. Boutons : `Rafraîchir`, `Supprimer la sélection ✗`.

### 6.3 Workflow de suppression

1. Popup de confirmation : liste des fichiers, taille totale, action irréversible.
2. Si checkbox NAS active : scan du dossier NAS Masters + dossier perso, vérification présence et taille. Tout fichier sans sauvegarde vérifiée est **retiré de la sélection** avec toast explicite (*"X fichiers non trouvés sur le NAS — suppression bloquée"*).
3. `pkexec vm-tool-helper delete-in-images <f1> <f2> ... <fn>` en un seul appel (un seul prompt polkit).
4. Rafraîchissement auto de la jauge d'espace et de la table.

### 6.4 Garde-fous

- Aucune suppression possible sur le NAS depuis l'outil.
- Aucune suppression possible d'un fichier référencé par un domaine libvirt.
- Vérification NAS activée par défaut.
- Journal des suppressions dans le log.

---

## 7. Paramètres et configuration

### 7.1 Boîte de dialogue Paramètres

Trois sections :

**NAS**
- Serveur (défaut : `192.168.60.2`)
- Partage Masters (défaut : `hai-vm`)
- Dossier perso (texte libre, ex: `hai-vm-jtalbourdet`)
- Utilisateur SMB
- Mot de passe (checkbox `Stocker dans keyring`)
- Bouton `Tester la connexion`

**VM par défaut** (utilisés par le flux Restauration mode `nouvelle_vm`)
- RAM (Mo) — défaut 8192
- CPU (cœurs) — défaut 4

**Avancé**
- Dossier staging (défaut : `~/.cache/vm-tool/staging`)
- Seuil d'alerte disque (défaut : 20 %)

### 7.2 Fichier de configuration

`~/.config/vm-tool/config.toml`, créé au premier lancement avec les défauts :

```toml
[nas]
server = "192.168.60.2"
masters_share = "hai-vm"
personal_folder = ""          # vide par défaut, à configurer au 1er lancement
username = ""

[vm_defaults]
ram_mb = 8192
cpu_cores = 4

[advanced]
staging_dir = "~/.cache/vm-tool/staging"
disk_warning_threshold_pct = 20
```

Les secrets ne passent jamais dans ce fichier — uniquement dans le keyring (`keyring.set_password("vm-tool", username, password)`).

---

## 8. Sécurité — polkit et helper root

### 8.1 Principe

L'interface ne lance **jamais** `pkexec cp/mv/rm` directement sur des chemins arbitraires. Toutes les opérations root passent par un helper bash unique `/usr/local/libexec/vm-tool-helper` qui valide strictement ses arguments.

### 8.2 Helper root

```bash
#!/usr/bin/env bash
# /usr/local/libexec/vm-tool-helper
set -euo pipefail

IMAGES_DIR="/var/lib/libvirt/images"
SAFE_NAME='^[a-zA-Z0-9_-]{1,64}\.qcow2$'

action="$1"; shift

case "$action" in
  move-to-images)
    src="$1"; dst_name="$2"
    [[ "$dst_name" =~ $SAFE_NAME ]] || { echo "nom invalide"; exit 2; }
    [[ -f "$src" ]] || { echo "source introuvable"; exit 2; }
    mv -- "$src" "$IMAGES_DIR/$dst_name"
    chown root:root "$IMAGES_DIR/$dst_name"
    chmod 600 "$IMAGES_DIR/$dst_name"
    ;;
  copy-from-images)
    name="$1"; dst="$2"
    [[ "$name" =~ $SAFE_NAME ]] || { echo "nom invalide"; exit 2; }
    [[ "$dst" == /home/* ]] || { echo "destination non autorisée"; exit 2; }
    cp -- "$IMAGES_DIR/$name" "$dst"
    chown --reference="$(dirname "$dst")" "$dst"
    ;;
  delete-in-images)
    for name in "$@"; do
      [[ "$name" =~ $SAFE_NAME ]] || { echo "nom invalide: $name"; exit 2; }
      rm -f -- "$IMAGES_DIR/$name"
    done
    ;;
  *)
    echo "action inconnue: $action"; exit 2
    ;;
esac
```

### 8.3 Policy polkit

`/usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy` déclare **une seule** action `com.hexa-ai.vm-tool.helper` exécutant `/usr/local/libexec/vm-tool-helper`, avec authentification `auth_admin_keep` (une seule saisie du mot de passe par session de 5 min).

### 8.4 Menaces écartées

- L'utilisateur ne peut pas faire écrire le helper ailleurs que `/var/lib/libvirt/images/` (chemin codé en dur).
- Les noms de fichiers sont bornés par regex stricte.
- Pas d'expansion shell des arguments (`--` partout, `"$var"` toujours entre guillemets).
- Aucun moyen de faire écraser un fichier du NAS depuis le helper (le helper ne voit que les chemins locaux).

---

## 9. Logs et observabilité

- Fichier : `~/.local/state/vm-tool/vm-tool.log`, rotation 5 Mo × 5 backups (`RotatingFileHandler`).
- Niveau `INFO` par défaut, `DEBUG` activable via la variable d'environnement `VM_TOOL_DEBUG=1`.
- Chaque opération de I/O (copy, move, rm) logge : timestamp, utilisateur, action, chemin source/dest, taille, durée, succès/échec.
- Bouton `Voir les logs` dans la barre de statut ouvre le fichier avec l'éditeur par défaut.

---

## 10. Déploiement et maintenance

### 10.1 `install.sh`

1. Vérifie Python ≥ 3.10, libvirt-clients, gio — installe ce qui manque via `sudo apt install` (prompt).
2. Crée `~/.local/share/vm-tool/venv` et `pip install -e /chemin/du/repo`.
3. Copie `desktop/vm-tool.desktop` dans `~/.local/share/applications/` et l'icône dans `~/.local/share/icons/hicolor/128x128/apps/`.
4. Via `sudo` : copie `polkit/com.hexa-ai.vm-tool.policy` dans `/usr/share/polkit-1/actions/` et `helper/vm-tool-helper` dans `/usr/local/libexec/` (chmod 755, owned root).
5. Test : `gio mount` sur le partage masters pour valider la connectivité (optionnel).

### 10.2 `update.sh`

```bash
#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
git pull --ff-only
~/.local/share/vm-tool/venv/bin/pip install -e .
# Si la policy ou le helper changent, prompt sudo pour les réinstaller.
```

### 10.3 `uninstall.sh`

Nettoie tout ce que `install.sh` a posé : venv, `.desktop`, icône, policy polkit, helper root. Laisse intacts la config utilisateur et les logs (l'utilisateur peut toujours les supprimer manuellement).

---

## 11. Tests

### 11.1 Couverture unitaire (pytest)

- `test_config.py` : chargement TOML, défauts, migration, expansion de `~`.
- `test_images.py` : listing du dossier, parsing de tailles, détection de noms.
- `test_domains.py` : parsing du XML libvirt (mocké), extraction des chemins de disques.
- `test_orphan_detection.py` : croisement fichiers / domaines, fichiers non-qcow2 ignorés, chemins relatifs/absolus.
- `test_name_validation.py` : regex de noms de VM, noms limites, caractères interdits.

### 11.2 Non couvert (hors scope v1)

- Tests GUI automatisés (Qt Test).
- Tests E2E avec vrai libvirt + vrai NAS.
- Tests de charge sur copies de 129 Go.

Validation manuelle obligatoire avant release sur un poste de référence : exécuter les trois flux de bout en bout avec une VM réelle de petite taille (ex: 5 Go pour aller vite).

---

## 12. Risques et points de vigilance

| Risque | Mitigation |
|--------|------------|
| Coupure NAS sur copie 129 Go | Staging local + reprise ; timeout réseau détecté et popup explicite |
| Utilisateur sauvegarde une VM démarrée (incohérence QCOW2) | VM démarrées grisées dans l'UI |
| Écrasement accidentel d'un master partagé | Destination par défaut = dossier perso ; confirmation explicite avec date |
| Suppression d'un fichier non sauvegardé | Vérification NAS activée par défaut |
| `virt-install` échoue silencieusement | Fallback sur assistant `virt-manager` + affichage du code de retour |
| Versionnage manuel des fichiers sur le NAS | Auto-increment proposé, éditable |
| Deux utilisateurs écrivent simultanément dans le dossier Masters | Hors scope v1 — convention humaine (dossier Masters en lecture seule côté NAS serait idéal, à voir avec l'admin Synology) |

---

## 13. Prochaines étapes

1. Validation de ce spec par l'utilisateur.
2. Passage à la skill `superpowers:writing-plans` pour produire le plan détaillé d'implémentation (découpage en étapes testables, ordre d'exécution, commits jalons).
3. Implémentation en subagent-driven ou manuelle selon préférence.
