import kuzu

def inspect_kuzu_details():
    db = kuzu.Database("data/memory/kuzu_cpg.db")
    conn = kuzu.Connection(db)
    
    tables_res = conn.execute("CALL show_tables() RETURN *;")
    tables = []
    while tables_res.has_next():
        row = tables_res.get_next()
        tables.append((row[1], row[2])) # name, type
        
    print(f"Total tables in kuzu_cpg.db: {len(tables)}")
    node_tables = [name for name, t in tables if t == 'NODE']
    rel_tables = [name for name, t in tables if t == 'REL']
    
    total_nodes = 0
    print("\n--- Node Tables ---")
    for nt in node_tables:
        res = conn.execute(f"MATCH (n:{nt}) RETURN count(n);")
        cnt = res.get_next()[0]
        total_nodes += cnt
        print(f"  {nt}: {cnt} nodes")
        
    total_rels = 0
    print("\n--- Rel Tables ---")
    for rt in rel_tables:
        res = conn.execute(f"MATCH ()-[r:{rt}]->() RETURN count(r);")
        cnt = res.get_next()[0]
        total_rels += cnt
        print(f"  {rt}: {cnt} relationships")
        
    print(f"\nSummary for kuzu_cpg.db: {total_nodes} nodes, {total_rels} relationships across {len(node_tables)} node tables and {len(rel_tables)} relationship tables.")

if __name__ == "__main__":
    inspect_kuzu_details()
