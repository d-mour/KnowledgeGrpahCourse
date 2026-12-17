from rdflib import Graph, Namespace, URIRef
import pandas as pd
from queries import *
import owlrl

g = Graph()

def sparql_to_dataframe(results):
    cols = [str(var) for var in results.vars]
    rows = []
    for row in results:
        rows.append([str(val) if val is not None else "" for val in row])
    return pd.DataFrame(rows, columns=cols)


owlrl.DeductiveClosure(owlrl.RDFS_OWLRL_Semantics).expand(g)

g.parse("verne_filled.ttl", format="turtle") 

VERNE = Namespace("http://www.semanticweb.org/grigory/ontologies/2026/10/untitled-ontology-4")
g.bind("v", VERNE)

results = g.query(q7_evolution)

df_timeline = sparql_to_dataframe(results)
print(df_timeline.to_markdown())

print(f"Граф загружен. Количество триплетов (связей): {len(g)}")