from tools.init_check import parse_scopes, scope_check

GH = """github.com
  ✓ Logged in to github.com account someone (keyring)
  - Token: gho_************************************
  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'
"""


def test_parse_scopes():
    assert parse_scopes(GH) == {"gist", "read:org", "repo", "workflow"}


def test_parse_scopes_absent():
    assert parse_scopes("not logged in") is None


def test_scope_check_flags_extra_scopes():
    ok, detail = scope_check({"gist", "repo", "workflow"})
    assert not ok and "gist" in detail


def test_scope_check_exact_passes():
    assert scope_check({"repo", "workflow"}) == (True, "repo, workflow")


def test_scope_check_missing_fails():
    ok, detail = scope_check({"repo"})
    assert not ok and "workflow" in detail
