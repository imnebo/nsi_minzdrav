import csv
import os
import sqlite3

CSV_PATH = "nmu.csv"
DB_PATH = "nmu.db"


def detect_encoding_and_delimiter(file_path):
  """Автоматически определяет кодировку (utf-8 или cp1251) и разделитель."""
  for enc in ("utf-8-sig", "cp1251", "utf-8"):
    try:
      with open(file_path, "r", encoding=enc) as f:
        sample = f.read(4096)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        return enc, delimiter
    except UnicodeDecodeError:
      continue
  raise ValueError(
      "Не удалось определить кодировку файла. Сохраните CSV в UTF-8."
  )


def build_database():
  if not os.path.exists(CSV_PATH):
    print(f"Ошибка: файл '{CSV_PATH}' не найден в текущей папке.")
    return

  if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

  encoding, delimiter = detect_encoding_and_delimiter(CSV_PATH)
  print(f"Обнаружена кодировка: {encoding}, разделитель: '{delimiter}'")

  conn = sqlite3.connect(DB_PATH)
  cursor = conn.cursor()

  # 1. Основная таблица с B-tree индексом для поиска по S_CODE
  cursor.execute("""
        CREATE TABLE services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            status TEXT NOT NULL
        )
    """)
  cursor.execute(
      "CREATE INDEX idx_services_code ON services (code COLLATE NOCASE)"
  )

  # 2. Виртуальная таблица FTS5 для полнотекстового поиска по названию
  cursor.execute("""
        CREATE VIRTUAL TABLE services_fts USING fts5(
            name,
            content='services',
            content_rowid='id',
            tokenize='unicode61'
        )
    """)

  with open(CSV_PATH, mode="r", encoding=encoding) as f:
    reader = csv.DictReader(f, delimiter=delimiter)

    # Приводим заголовки к верхнему регистру без пробелов для надежности
    if reader.fieldnames:
      reader.fieldnames = [h.strip().upper() for h in reader.fieldnames]

    if not reader.fieldnames or "S_CODE" not in reader.fieldnames:
      print(
          f"Ошибка: колонка S_CODE не найдена. Доступные колонки:"
          f" {reader.fieldnames}"
      )
      return

    rows = []
    for row in reader:
      raw_code = (row.get("S_CODE") or "").strip()
      name = (row.get("NAME") or "").strip()
      date_out = (row.get("DATEOUT") or "").strip()

      # Нормализуем код: верхний регистр, замена русских А/В на латинские A/B
      code = raw_code.upper().replace("А", "A").replace("В", "B")
      status = f"Исключена: {date_out}" if date_out else "Актуальна"

      if code and name:
        rows.append((code, name, status))

    cursor.executemany(
        "INSERT INTO services (code, name, status) VALUES (?, ?, ?)", rows
    )
    cursor.execute(
        "INSERT INTO services_fts (rowid, name) SELECT id, name FROM services"
    )

  conn.commit()

  # Выводим первые 3 строки для проверки, что S_CODE загрузился правильно
  cursor.execute("SELECT code, name, status FROM services LIMIT 3")
  sample_rows = cursor.fetchall()
  conn.close()

  print(f"Готово! В базу '{DB_PATH}' загружено {len(rows)} услуг.")
  print("Пример загруженных данных:")
  for r in sample_rows:
    print(f"  {r[0]} | {r[1][:60]}... | {r[2]}")


if __name__ == "__main__":
  build_database()
