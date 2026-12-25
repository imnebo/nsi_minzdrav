import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DB_PATH = Path(__file__).resolve().with_name("nmu.db")
MAX_LIMIT = 100

# В mcp 1.x host и port задаются в конструкторе: run() их не принимает.
mcp = FastMCP(
    "nmu",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", 8000)),
)


def _fetch(sql: str, params: tuple) -> list[dict[str, str]]:
    # mode=ro гарантирует, что nmu.db не будет изменена.
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, params)]


def _clamp(limit: int) -> int:
    # Отрицательный LIMIT в SQLite означает «без ограничения».
    return max(1, min(limit, MAX_LIMIT))


@mcp.tool()
def search_medical_service(query: str, limit: int = 10) -> list[dict[str, str]]:
    """Полнотекстовый поиск медицинских услуг по названию.

    Каждое слово запроса ищется по началу (префиксу), все слова обязательны.
    limit: от 1 до 100.
    """
    # Кавычки не дают знакам препинания и словам AND/OR/NOT сломать синтаксис FTS5.
    match = " ".join(f'"{word}"*' for word in re.findall(r"\w+", query))
    if not match:
        return []
    return _fetch(
        "SELECT s.code, s.name, s.status FROM services s "
        "JOIN services_fts f ON s.id = f.rowid "
        "WHERE services_fts MATCH ? LIMIT ?",
        (match, _clamp(limit)),
    )


@mcp.tool()
def get_service_by_code(code: str, limit: int = 15) -> list[dict[str, str]]:
    """Поиск услуг по точному коду или его началу (префиксу).

    limit: от 1 до 100.
    """
    normalized_code = code.strip().upper().replace("А", "A").replace("В", "B")
    if not normalized_code:
        return []
    return _fetch(
        "SELECT code, name, status FROM services WHERE code LIKE ? LIMIT ?",
        (f"{normalized_code}%", _clamp(limit)),
    )


if __name__ == "__main__":
    mcp.run(transport="sse")
