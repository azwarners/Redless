from minisweagent.models.utils.inference_cancel import confirm_dedicated_server_idle


class SlotResponse:
    status_code = 200

    def __init__(self, records):
        self.records = records

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def json(self):
        return self.records


def test_only_explicit_idle_slots_confirm_stop(monkeypatch):
    seen = []

    def get(url, **kwargs):
        seen.append(url)
        return SlotResponse([{"is_processing": False}])

    monkeypatch.setattr("minisweagent.models.utils.inference_cancel.requests.get", get)
    assert confirm_dedicated_server_idle("http://local:8080/v1/chat/completions", {}, 1)
    assert seen == ["http://local:8080/slots"]


def test_invalid_or_empty_slot_report_is_not_confirmation(monkeypatch):
    for records in ([], {}, [{}], [{"is_processing": 0}]):
        monkeypatch.setattr("minisweagent.models.utils.inference_cancel.requests.get",
                            lambda *a, **k: SlotResponse(records))
        assert not confirm_dedicated_server_idle("http://local/v1/chat/completions", {}, 1)
