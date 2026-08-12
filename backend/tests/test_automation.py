from app.automation.atlas_adapter import MockAtlasAdapter


def test_mock_adapter_types_and_verifies_label():
    adapter = MockAtlasAdapter()
    adapter.open_task("task-1")
    adapter.locate_label_field()
    label = "pick up red cup with right hand"
    adapter.enter_label(label)
    assert adapter.verify_entered_label(label)
