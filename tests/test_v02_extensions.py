from adobe_cep_turbo.v2_extensions import lint_extendscript_es3


def test_es3_linter_catches_es6_and_passes_clean_es3():
    bad_jsx = "const comp = app.project.activeItem;\nitems.map(x => x + 1);"
    issues = lint_extendscript_es3(bad_jsx)
    rules = {i["rule"] for i in issues}
    assert "es6_const" in rules
    assert "es6_arrow" in rules

    clean_jsx = "var comp = app.project.activeItem;\nfunction addOne(x) { return x + 1; }"
    assert lint_extendscript_es3(clean_jsx) == []
