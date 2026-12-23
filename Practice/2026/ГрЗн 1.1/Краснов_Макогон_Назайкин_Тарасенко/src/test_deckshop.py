
import requests
from bs4 import BeautifulSoup

url = "https://www.deckshop.pro/deck-builder/clan-wars/cards"

response = requests.get(
    url,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=30
)

soup = BeautifulSoup(response.text, "html.parser")

# Ищем заголовок категории Win conditions
element = soup.find(
    string=lambda text: text and "Win conditions" in text
)

if element:
    parent = element.parent

    for i in range(5):
        if parent is None:
            break

        print(f"\n--- Уровень {i + 1} ---")
        print(parent.name)
        print(parent.attrs)
        print(parent.prettify()[:4000])

        parent = parent.parent
else:
    print("Категория не найдена")
