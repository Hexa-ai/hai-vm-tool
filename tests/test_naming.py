import pytest
from vm_tool.naming import is_valid_vm_name, next_version_filename, sanitize_vm_name


class TestIsValidVmName:
    @pytest.mark.parametrize("name", ["win11", "win11-ISMA", "vm_42", "a"])
    def test_valid(self, name):
        assert is_valid_vm_name(name) is True

    @pytest.mark.parametrize(
        "name",
        ["", " ", "a b", "nom.avec.point", "a" * 65, "../etc/passwd", "nom/slash"],
    )
    def test_invalid(self, name):
        assert is_valid_vm_name(name) is False


class TestSanitizeVmName:
    def test_strips_qcow2_extension(self):
        assert sanitize_vm_name("win11-base.qcow2") == "win11-base"

    def test_trims_whitespace(self):
        assert sanitize_vm_name("  vm-1  ") == "vm-1"


class TestNextVersionFilename:
    def test_first_version_when_no_match(self):
        assert next_version_filename("win11-ISMA", []) == "win11-ISMA-V1.qcow2"

    def test_picks_max_plus_one(self):
        existing = ["win11-ISMA-V1.qcow2", "win11-ISMA-V3.qcow2", "other.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V4.qcow2"

    def test_ignores_unrelated_files(self):
        existing = ["win11-TIA-V7.qcow2", "win11.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V1.qcow2"

    def test_case_sensitive_prefix(self):
        existing = ["win11-isma-V2.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V1.qcow2"
