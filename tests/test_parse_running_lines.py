from mevzuatai.parse.units import _Line, drop_running_lines


def _line(text: str, page: int, y: float) -> _Line:
    return _Line(text, page, 70, y, 400, y + 10, False)


def test_running_header_is_dropped_but_repeated_body_text_is_not() -> None:
    head = [_line("FÜ Senato Esasları", p, 45.2) for p in range(2, 10)]
    body = [_line("MADDE 5- (1) Kural.", 2, 200), _line("a) aynı ifade", 3, 200), _line("a) aynı ifade", 4, 510)]  # fmt: skip
    assert drop_running_lines(head + body, 9) == body
    assert drop_running_lines(head[:2] + body, 2) == head[:2] + body  # too few pages to tell
