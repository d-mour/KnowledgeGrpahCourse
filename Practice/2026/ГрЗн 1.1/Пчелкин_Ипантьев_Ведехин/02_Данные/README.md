# 02. Данные

Для структурированных сведений о персонажах, эпизодах, видах и кораблях использован STAPI. Сведения о событиях, конфликтах и первых контактах уточнялись по Memory Alpha. Подход к сбору и моделированию описан в [материалах второго этапа](Star-Trek-KG-Stage-2.pdf).

- [Star Trek API](https://stapi.co/)
- [Memory Alpha · список эпизодов оригинального сериала](https://memory-alpha.fandom.com/wiki/Star_Trek:_The_Original_Series)
- [Memory Alpha · конфликты](https://memory-alpha.fandom.com/wiki/Conflicts)
- [Memory Alpha · первые контакты](https://memory-alpha.fandom.com/wiki/First_contacts)

Исходный снимок графа содержит 7 854 RDF-триплета. Для эмбеддингов отобраны 3 637 объектных связей между именованными экземплярами. Рабочий снимок хранится локально как `startrek.ttl`. Скрипт обработки локальных выгрузок и описание входных JSON находятся в [разделе RDFLib](../05_RDFLib/README.md).
