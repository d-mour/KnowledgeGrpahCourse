from bs4 import BeautifulSoup
import csv
import re

INPUT_FILE = "luminas.html"
OUTPUT_FILE = "luminas.csv"


def parse_luminas():

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    luminas = []

    for row in soup.find_all("tr"):

        cells = row.find_all("td", recursive=False)

        if len(cells) != 4:
            continue

        # Название
        h5 = cells[0].find("h5")

        if not h5:
            continue

        name = ""

        # Ищем текстовую ссылку с названием
        for link in h5.find_all("a"):

            if link.find("img"):
                continue

            text = link.get_text(strip=True)

            if text:
                name = text
                break

        if not name:
            continue

        # Категория — сохраняем целиком, включая запятые
        category = cells[1].get_text(" ", strip=True)

        # Эффект
        effect = cells[2].get_text(" ", strip=True)

        # Стоимость
        cost_text = cells[3].get_text(" ", strip=True)

        match = re.search(r"\d+", cost_text)

        if not match:
            continue

        cost = int(match.group())

        luminas.append([
            name,
            category,
            effect,
            cost
        ])

    return luminas


def save_csv(luminas):

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        writer = csv.writer(
            f,
            delimiter=";",
            quoting=csv.QUOTE_MINIMAL
        )

        writer.writerow([
            "Название",
            "Категория",
            "Эффект",
            "Стоимость Lumina Points"
        ])

        writer.writerows(luminas)


def main():

    luminas = parse_luminas()

    save_csv(luminas)

    print(f"Найдено люмин: {len(luminas)}")
    print(f"Сохранено: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()