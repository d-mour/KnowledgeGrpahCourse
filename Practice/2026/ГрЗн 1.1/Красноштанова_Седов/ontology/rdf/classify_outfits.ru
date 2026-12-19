PREFIX wg: <https://example.org/wardrobe/ontology#>
PREFIX group: <https://example.org/wardrobe/vocab/fashionpedia/category-group/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

INSERT { ?outfit a wg:OnePieceBaseOutfit }
WHERE {
    ?outfit a wg:Outfit ;
            wg:hasEntry ?base .
    ?base a wg:OutfitEntry ;
          wg:fillsRole wg:BaseUpper, wg:BaseLower ;
          wg:item ?item .
    ?item a wg:ItemDescription ;
          wg:hasCategory/skos:broader group:wholebody .
} ;

INSERT { ?outfit a wg:SeparateBaseOutfit }
WHERE {
    ?outfit a wg:Outfit ;
            wg:hasEntry ?upper, ?lower .
    ?upper a wg:OutfitEntry ;
           wg:fillsRole wg:BaseUpper ;
           wg:item ?top .
    ?top a wg:ItemDescription ;
         wg:hasCategory/skos:broader group:upperbody .
    ?lower a wg:OutfitEntry ;
           wg:fillsRole wg:BaseLower ;
           wg:item ?bottom .
    ?bottom a wg:ItemDescription ;
            wg:hasCategory/skos:broader group:lowerbody .
} ;

INSERT { ?outfit a wg:LayeredOutfit }
WHERE {
    ?outfit a wg:Outfit ;
            wg:hasEntry ?entry .
    ?entry a wg:OutfitEntry ;
           wg:fillsRole ?role .
    VALUES ?role { wg:MidLayer wg:OuterLayer }
}
