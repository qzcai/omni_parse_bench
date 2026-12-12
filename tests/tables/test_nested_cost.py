# ruff: noqa: E501
"""Reading nested tables costs no more than the size of what they hold (a table holds the rows of the tables nested in it)."""
import time

from omni_parse_bench import tables


def nested(depth: int) -> str:
    return "".join(f"<table><tr><td>x{i}<br>y</td><td>" for i in range(depth)) + "core" + "</td></tr></table>" * depth


def cpu(depth: int) -> float:
    tables.parse.cache_clear()
    page = nested(depth)
    start = time.process_time()
    tables.parse(page)
    return time.process_time() - start


def test_a_cell_is_read_twice_at_most_however_deep_the_tables_nest():
    reads = []
    real = tables._CellReads._read

    def counting(td, in_thead):
        reads.append(id(td))
        return real(td, in_thead)

    tables._CellReads._read = staticmethod(counting)
    try:
        tables.parse.cache_clear()
        tables.parse(nested(40))
    finally:
        tables._CellReads._read = staticmethod(real)
    assert len(reads) <= 2 * 80 and max(reads.count(i) for i in set(reads)) <= 2
    tables.parse.cache_clear()


def test_the_cost_of_nested_tables_is_quadratic_at_worst():
    """Cost per doubling of depth stays near 4 (the cells of table k hold what is nested in them): the cubic cost of reading every cell again for each table around it was 7 to 8."""
    cpu(30)
    small, large = min(cpu(60) for _ in range(2)), min(cpu(120) for _ in range(2))
    assert large < 6 * small, (small, large)


def test_a_deep_page_is_read_in_bounded_time():
    assert cpu(200) < 8.0
