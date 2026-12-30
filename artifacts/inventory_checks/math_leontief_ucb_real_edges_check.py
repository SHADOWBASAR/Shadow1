"""Read-only, independent sparse Leontief diagnostic over the existing L2 DualGraphEdge.
No mutation of the graph, production worker, oracle, or labels. Graph edge weights are
explicitly diagnostic assumptions; the production runner does NOT consume these edges.
"""
import json
import hashlib
import pathlib
import sys
import kuzu
import numpy as np
root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from scripts.ops.run_jetson_29k_cpg_warp_leontief import _SparseOperator, _solve_neumann_sparse

db_path = root / 'data/memory/kuzu_db'
conn = kuzu.Connection(kuzu.Database(str(db_path), read_only=True))
nodes = conn.execute('MATCH (n:DualGraphNode) RETURN n.node_id,n.protocol_name,n.node_label ORDER BY n.node_id').get_as_df()
edges = conn.execute('MATCH (a:DualGraphNode)-[e:DualGraphEdge]->(b:DualGraphNode) RETURN a.node_id,b.node_id,e.edge_id,e.edge_type,a.protocol_name,b.protocol_name ORDER BY e.edge_id').get_as_df()
ids = {str(row[0]): i for i,row in enumerate(nodes.itertuples(index=False, name=None))}
# Constant diagnostic weight does not claim to be an observed economic coefficient.
weight = 0.10
rows = np.array([ids[str(row[1])] for row in edges.itertuples(index=False, name=None)], dtype=np.int64)
cols = np.array([ids[str(row[0])] for row in edges.itertuples(index=False, name=None)], dtype=np.int64)
vals = np.full(len(rows), weight, dtype=np.float64)
n = len(ids)
op = _SparseOperator(n, rows, cols, vals, use_cuda=False)
# Structural exposures only, not a ground-truth vulnerability oracle.
d = np.array([1.0 if 'Function' in str(row[2]) or 'Oracle' in str(row[2]) or 'Pool' in str(row[2]) else 0.1 for row in nodes.itertuples(index=False, name=None)])
c = np.array([1.0 if 'SecurityProperty' in str(row[2]) else 0.1 for row in nodes.itertuples(index=False, name=None)])
alpha = .85
x,_,p_l1,p_linf,_,_ = _solve_neumann_sparse(op,d,alpha=alpha,tol=1e-12,max_iters=200)
y,_,a_l1,a_linf,_,_ = _solve_neumann_sparse(op,c,alpha=alpha,transpose=True,tol=1e-12,max_iters=200)
# A graph update on a connected target is a diagnostic priority update, never a production write.
first = edges.iloc[0]
src,dst = str(first.iloc[0]),str(first.iloc[1]); si,di=ids[src],ids[dst]
delta = float(x[di] - d[di]); adjoint_delta=float(y[si]-c[si])
rank=np.argsort(-x,kind='stable')[:8]
out={'source':'data/memory/kuzu_db (read_only)','input_sha256':hashlib.sha256(db_path.read_bytes()).hexdigest(),'nodes':n,'edges':len(edges),'cross_protocol_edges':int((edges.iloc[:,4].fillna('')!=edges.iloc[:,5].fillna('')).sum()),'assumed_uniform_edge_weight':weight,'primal_rel_l1':p_l1,'primal_rel_linf':p_linf,'adjoint_rel_l1':a_l1,'adjoint_rel_linf':a_linf,'diagnostic_priority_update':{'edge_id':str(first.iloc[2]),'source':src,'target':dst,'target_direct':float(d[di]),'target_after_cascade':float(x[di]),'target_delta':delta,'source_adjoint_delta':adjoint_delta},'top_k':[{'target':str(nodes.iloc[int(i),0]),'score':float(x[i])} for i in rank]}
assert len(edges)>0 and int(out['cross_protocol_edges'])>0 and delta>0 and max(p_l1,p_linf,a_l1,a_linf)<1e-12
print(json.dumps(out,indent=2))
