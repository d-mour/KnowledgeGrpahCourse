q1_roots = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?scienceName ?scienceYear ?fictDeviceName ?novelName ?novelYear
WHERE {
    ?fictDevice a v:Вымышленные_изобретения ;
                v:основано_на_науке ?scienceSource ;
                v:придумано_в_книге ?novel ;
                rdfs:label ?fictDeviceName .
                
    ?scienceSource v:Год_публикации ?scienceYear ;
                   rdfs:label ?scienceName .
                   
    ?novel v:Год_публикации ?novelYear ;
           rdfs:label ?novelName .
           
    # ДО или ВО ВРЕМЯ написания
    FILTER(?scienceYear <= ?novelYear)
    
    FILTER(LANG(?scienceName) = "ru")
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?novelName) = "ru")
}
ORDER BY ?scienceYear
"""

q2_concepts = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?conceptName ?fictDeviceName ?realInventionName
WHERE {
    ?concept a v:Абстрактная_идея ;
             rdfs:label ?conceptName .
             
    ?fictDevice v:реализует_концепт_в_книге ?concept ;
                v:придумано_в_книге ?novel ;
                rdfs:label ?fictDeviceName .
    ?novel v:Год_публикации ?novelYear .
    
    ?realInv v:воплощает_концепт_в_реальности ?concept ;
             v:Год_создания_реального_изобретения ?realYear ;
             rdfs:label ?realInventionName .
             
    # Проверка, что реальность наступила после выхода книги
    FILTER(?realYear > ?novelYear)
    
    FILTER(LANG(?conceptName) = "ru")
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?realInventionName) = "ru")
}
"""

q3_inspiration = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?scientistName ?inspirationName ?type
WHERE {
    {
        ?scientist v:вдохновлен_романом ?inspiration ;
                   rdfs:label ?scientistName .
        ?inspiration rdfs:label ?inspirationName .
        BIND("Вдохновлен сюжетом книги" AS ?type)
    }
    UNION
    {
        ?scientist v:вдохновлен_изобретением ?inspiration ;
                   rdfs:label ?scientistName .
        ?inspiration rdfs:label ?inspirationName .
        BIND("Вдохновлен конкретным устройством" AS ?type)
    }
    FILTER(LANG(?scientistName) = "ru")
    FILTER(LANG(?inspirationName) = "ru")
}
"""

q4_gap = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?conceptName ?fictDeviceName ?novelYear ?realInventionName ?realYear ?gapYears
WHERE {
    ?fictDevice v:реализует_концепт_в_книге ?concept ;
                v:придумано_в_книге ?novel ;
                rdfs:label ?fictDeviceName .
    ?novel v:Год_публикации ?novelYear .
    
    ?concept rdfs:label ?conceptName .
    
    ?realInv v:воплощает_концепт_в_реальности ?concept ;
             v:Год_создания_реального_изобретения ?realYear ;
             rdfs:label ?realInventionName .
             
    BIND((?realYear - ?novelYear) AS ?gapYears)
    
    FILTER(LANG(?conceptName) = "ru")
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?realInventionName) = "ru")
}
ORDER BY DESC(?gapYears)
"""

q5_creators = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?conceptName ?fictHeroName ?fictDeviceName ?realScientistName ?realInventionName
WHERE {
    ?concept a v:Абстрактная_идея ;
             rdfs:label ?conceptName .
             
    # Вымышленная ветка
    ?fictDevice v:реализует_концепт_в_книге ?concept ;
                v:изобретено_в_романе ?fictHero ;
                rdfs:label ?fictDeviceName .
    ?fictHero rdfs:label ?fictHeroName .
    
    # Реальная ветка
    ?realInv v:воплощает_концепт_в_реальности ?concept ;
             v:изобретено_в_реальности ?realScientist ;
             rdfs:label ?realInventionName .
    ?realScientist rdfs:label ?realScientistName .
    
    FILTER(LANG(?conceptName) = "ru")
    FILTER(LANG(?fictHeroName) = "ru")
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?realScientistName) = "ru")
    FILTER(LANG(?realInventionName) = "ru")
}
"""

q6_failures = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?fictDeviceName ?novelName
WHERE {
    ?fictDevice a v:Вымышленные_изобретения ;
                v:Физически_корректно "false"^^xsd:boolean ;
                v:придумано_в_книге ?novel ;
                rdfs:label ?fictDeviceName .
                
    ?novel rdfs:label ?novelName .
    
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?novelName) = "ru")
}
"""

q7_evolution = """
PREFIX v: <http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?scienceName ?fictDeviceName ?conceptName ?realInventionName ?realScientistName
WHERE {
    # 1. Корни
    ?fictDevice v:основано_на_науке ?scienceSource ;
                rdfs:label ?fictDeviceName .
    ?scienceSource rdfs:label ?scienceName .
    
    # 2. Мост
    ?fictDevice v:реализует_концепт_в_книге ?concept .
    ?concept rdfs:label ?conceptName .
    
    # 3. Реализация
    ?realInv v:воплощает_концепт_в_реальности ?concept ;
             rdfs:label ?realInventionName .
             
    # 4. Создатель реальности
    OPTIONAL {
        ?realInv v:изобретено_в_реальности ?realScientist .
        ?realScientist rdfs:label ?realScientistName .
        FILTER(LANG(?realScientistName) = "ru")
    }
    
    FILTER(LANG(?scienceName) = "ru")
    FILTER(LANG(?fictDeviceName) = "ru")
    FILTER(LANG(?conceptName) = "ru")
    FILTER(LANG(?realInventionName) = "ru")
}
"""