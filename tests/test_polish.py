from sohbat.polish import polish


def test_polish():
    assert polish(" um hello   world uh ") == "Hello world."
    assert polish("what?") == "What?"
    assert polish("  ") == ""
    assert polish("um hi", False) == "Um hi."
    assert polish("umbrella") == "Umbrella."


def test_rtl_detection_for_overlay():
    from sohbat.ui.pill import is_rtl
    assert is_rtl("سلام دنیا")
    assert is_rtl("«سلام» world")
    assert not is_rtl("Hello سلام")
    assert not is_rtl("123 ...")
