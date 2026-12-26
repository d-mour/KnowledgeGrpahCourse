from bs4 import BeautifulSoup
import csv
import re

INPUT_FILE = "skills.html"
OUTPUT_FILE = "skills.csv"


def clean_text(cell):
    """Извлекает текст ячейки, сохраняя разделение абзацев."""
    # Удаляем изображения, чтобы их alt-текст не попадал в описание
    for img in cell.find_all("img"):
        img.decompose()

    # Заменяем переносы абзацев на разделители
    for p in cell.find_all("p"):
        p.insert_before("\n")
        p.insert_after("\n")

    text = cell.get_text(" ", strip=True)

    # Нормализуем пробелы
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def parse_skills():
    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        soup = BeautifulSoup(file, "html.parser")

    skills = []

    for row in soup.find_all("tr"):
        cells = row.find_all("td", recursive=False)

        # В таблице навыков ровно 5 ячеек
        if len(cells) != 5:
            continue

        # Название берём из текстовой ссылки внутри h5
        h5 = cells[0].find("h5")
        if not h5:
            continue

        name_link = h5.find(
            "a",
            href=True,
            string=True
        )

        if not name_link:
            # Запасной вариант: ищем ссылку без изображения
            for link in h5.find_all("a"):
                if not link.find("img"):
                    name_link = link
                    break

        if not name_link:
            continue

        name = name_link.get_text(" ", strip=True)

        # Стоимость AP
        ap_text = cells[1].get_text(" ", strip=True)
        ap_match = re.search(r"\d+", ap_text)

        if not ap_match:
            continue

        ap_cost = int(ap_match.group())

        # Остальные поля
        character = clean_text(cells[2])
        prerequisite = clean_text(cells[3])
        effect = clean_text(cells[4])

        skills.append([
            name,
            ap_cost,
            character,
            prerequisite,
            effect
        ])

    return skills


def save_csv(skills):
    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.writer(
            file,
            delimiter=";",
            quoting=csv.QUOTE_MINIMAL
        )

        writer.writerow([
            "Название",
            "Стоимость AP",
            "Персонаж",
            "Предварительное условие",
            "Эффект навыка"
        ])

        writer.writerows(skills)


if __name__ == "__main__":
    skills = parse_skills()
    save_csv(skills)

    print(f"Обработано навыков: {len(skills)}")
    print(f"Файл сохранён: {OUTPUT_FILE}")