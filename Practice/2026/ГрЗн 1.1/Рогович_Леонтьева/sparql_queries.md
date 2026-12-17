Вопрос 1. Какие классы яхт представлены в графе и сколько яхт относится к каждому классу?

Сколько яхт каждого класса представлено в выборке ORC за 2019 год?

PREFIX : <http://example.org/sailing-ontology#>

SELECT (IF(?class = :J70, "J70", "SB20") AS ?yachtClass)
       (STR(COUNT(DISTINCT ?yacht)) AS ?yachtCount)
WHERE {
  ?yacht a ?class ; :hasORCRecord ?record .
  ?record :hasDataSource :ORC_Data_ALL2019 .
  FILTER (?class IN (:J70, :SB20))
}
GROUP BY ?class
ORDER BY ?class


Вопрос 2. Какие сведения о яхте и об источнике её данных можно найти по парусному номеру?

Как называется яхта с парусным номером TUR/TUR48, кто её конструктор и из какого источника взята запись?


PREFIX : <http://example.org/sailing-ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT (STR(?name) AS ?boatName)
       (STR(?designer) AS ?designerName)
       (STR(?sourceLabel) AS ?dataSource)
WHERE {
  ?yacht :sailNumber ?sailNumber ; :boatName ?name ; :hasORCRecord ?record .
  FILTER (STR(?sailNumber) = "TUR/TUR48")
  ?record :designerName ?designer ; :hasDataSource ?source .
  ?source rdfs:label ?sourceLabel .
}


Вопрос 3. Какую скорость прогнозирует поляра яхты при заданной скорости и угле истинного ветра?

Какова прогнозная скорость ALBATROS при истинном ветре 20 узлов и угле 135°?


PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?speed) AS ?speedKnots)
WHERE {
  ?yacht :sailNumber ?sailNumber ; :hasORCRecord ?record .
  FILTER (STR(?sailNumber) = "TUR/TUR48")
  ?record :hasPolarPoint ?point .
  ?point :trueWindSpeed ?wind ; :trueWindAngle ?angle ; :boatSpeed ?speed .
  FILTER (?wind = 20 && ?angle = 135)
}



Вопрос 4. Как меняется прогнозная скорость яхты с усилением ветра при одном и том же угле к ветру?

Как меняется прогнозная скорость ALBATROS при угле 135° по мере усиления ветра?


PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?wind)  AS ?windKnots)
       (STR(?speed) AS ?speedKnots)
WHERE {
  ?yacht :sailNumber ?sailNumber ; :hasORCRecord/:hasPolarPoint ?point .
  FILTER (STR(?sailNumber) = "TUR/TUR48")
  ?point :trueWindSpeed ?wind ; :trueWindAngle ?angle ; :boatSpeed ?speed .
  FILTER (?angle = 135)
}
ORDER BY ?wind



Вопрос 5. При каком из углов, представленных в поляре, яхта развивает наибольшую скорость при заданной скорости ветра?

При каких углах из таблицы поляры ALBATROS достигает наибольшей скорости при ветре 20 узлов?


PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?angle) AS ?angleDeg)
       (STR(?speed) AS ?speedKnots)
WHERE {
  ?yacht :sailNumber ?sailNumber ; :hasORCRecord ?record .
  FILTER (STR(?sailNumber) = "TUR/TUR48")
  ?record :hasPolarPoint ?point .
  ?point :trueWindSpeed ?wind ; :trueWindAngle ?angle ; :boatSpeed ?speed .
  FILTER (?wind = 20)
  FILTER NOT EXISTS {
    ?record :hasPolarPoint ?other .
    ?other :trueWindSpeed ?otherWind ; :boatSpeed ?otherSpeed .
    FILTER (?otherWind = ?wind && ?otherSpeed > ?speed)
  }
}
ORDER BY ?angle



Вопрос 6. При каких углах к ветру яхта быстрее всего продвигается против ветра и по ветру и какова её VMG в каждом случае?

При каких оптимальных углах ALBATROS получает лучшую VMG против ветра и по ветру при ветре 20 узлов? Каковы значения VMG?


PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?beatAngle) AS ?beatAngleDeg)
       (STR(?beatVMG)   AS ?beatVMGKnots)
       (STR(?runAngle)  AS ?runAngleDeg)
       (STR(?runVMG)   AS ?runVMGKnots)
WHERE {
  ?yacht :sailNumber ?sailNumber ; :hasORCRecord/:hasVMGResult ?result .
  FILTER (STR(?sailNumber) = "TUR/TUR48")
  ?result :trueWindSpeed ?wind ; :beatAngle ?beatAngle ; :beatVMG ?beatVMG ;
          :runAngle ?runAngle ; :runVMG ?runVMG .
  FILTER (?wind = 20)
}



Вопрос 7. Как различаются медианные скорости яхт разных классов в одинаковых ветровых условиях и на скольких записях основано сравнение?

Какой класс имеет более высокую медианную прогнозную скорость при ветре 20 узлов и угле 135°? Сколько записей использовано для каждой медианы?


PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?className) AS ?yachtClass)
       (STR(?median)    AS ?medianKnots)
       (STR(?records)   AS ?recordCount)
WHERE {
  ?stat a :SpeedStatistic ; :statYachtClass ?className ;
        :trueWindSpeed ?wind ; :trueWindAngle ?angle ;
        :medianSpeed ?median ; :recordCount ?records .
  FILTER (?wind = 20 && ?angle = 135)
}
ORDER BY DESC(?median) ?className



Вопрос 8. При каких условиях преимущество одного класса над другим по медианной скорости достигает заданной величины?

При каких скоростях ветра из выборки на угле 135° медиана J/70 выше медианы SB20 как минимум на 1 узел?

PREFIX : <http://example.org/sailing-ontology#>

SELECT (STR(?wind)       AS ?windKnots)
       (STR(?j70Median)  AS ?j70MedianKnots)
       (STR(?sb20Median) AS ?sb20MedianKnots)
       (STR(?gap)        AS ?gapKnots)
WHERE {
  ?j a :SpeedStatistic ; :statYachtClass ?jClass ; :trueWindSpeed ?wind ;
     :trueWindAngle ?angle ; :medianSpeed ?j70Median .
  ?s a :SpeedStatistic ; :statYachtClass ?sClass ; :trueWindSpeed ?wind ;
     :trueWindAngle ?angle ; :medianSpeed ?sb20Median .
  FILTER (STR(?jClass) = "J70" && STR(?sClass) = "SB20")
  BIND (?j70Median - ?sb20Median AS ?gap)
  FILTER (?angle = 135 && ?gap >= 1)
}
ORDER BY ?wind

