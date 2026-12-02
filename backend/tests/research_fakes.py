"""Fake search results in the exact shapes the Anthropic API documents, so the parser is tested without a network."""
from types import SimpleNamespace

from app.research.agent import Raw


def search(query):
    return {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": query}}


def results(*urls):
    return {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1",
            "content": [{"type": "web_search_result", "url": u, "title": f"Page {i}", "encrypted_content": "xx", "page_age": None}
                        for i, u in enumerate(urls)]}


def error_result(code="max_uses_exceeded"):
    return {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1",
            "content": {"type": "web_search_tool_result_error", "error_code": code}}


def text(t, *cites):
    block = {"type": "text", "text": t}
    if cites:
        block["citations"] = [{"type": "web_search_result_location", "url": u, "title": "Title", "encrypted_index": "e", "cited_text": c}
                              for u, c in cites]
    return block


URL_A, URL_B = "https://www.musterfeld.example/ueber-uns", "https://register.example/hrb/12345"


def good_blocks():
    """What a typical successful run looks like, including the way the API splits text around cited passages."""
    return [
        text("I'll look this company up."), search("Musterfeld Sensorik GmbH Augsburg"), results(URL_A, URL_B),
        text("[GERMANY] "), text("Musterfeld Sensorik GmbH is based in Augsburg.", (URL_A, "Musterfeld Sensorik GmbH, Augsburg")), text("\n"),
        text("[EMPLOYEES=310] ", ), text("The company says it has 310 employees.", (URL_A, "Wir beschäftigen 310 Mitarbeiter")), text("\n"),
        text("[RD] "), text("It holds a patent on bearing monitoring.", (URL_B, "Patent DE 10 2020 123 456, Lagerüberwachung")),
    ]


class FakeResearcher:
    def __init__(self, blocks=None, stop_reason="end_turn", searches=1, error=None):
        self.blocks, self.stop_reason, self.searches, self.error, self.calls = blocks if blocks is not None else good_blocks(), stop_reason, searches, error, []

    def search(self, *, company, website, model):
        self.calls.append({"company": company, "website": website, "model": model})
        if self.error:
            raise self.error
        return Raw(blocks=self.blocks, stop_reason=self.stop_reason, searches=self.searches)


def as_objects(blocks):
    """The same blocks as SDK-style objects, to prove both shapes parse."""
    def conv(x):
        if isinstance(x, dict):
            return SimpleNamespace(**{k: conv(v) for k, v in x.items()})
        if isinstance(x, list):
            return [conv(i) for i in x]
        return x
    return conv(blocks)
