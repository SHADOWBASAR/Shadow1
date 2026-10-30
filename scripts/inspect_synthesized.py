import json

d = json.load(open('data/findings/synthesized_cross_protocol_defect_missions.json', encoding='utf-8'))
print('Keys:', list(d.keys()))
print('Missions count:', len(d['synthesized_cross_protocol_missions']))
for m in d['synthesized_cross_protocol_missions']:
    mid = m.get('mission_id', 'NO_ID')
    prots = m.get('protocols', [])
    triple = m.get('defect_triple', [])
    inv = m.get('invariant_violated', '')
    ext = m.get('net_extraction_usd', m.get('estimated_loss_usd', 0))
    fp = m.get('anti_fp_gate_rule8_status', 'N/A')
    wit = m.get('smt_witness', {})
    print(f"[{mid}] Prots: {prots} | Triple: {triple} | Ext: ${ext} | FP8: {fp} | Wit: {wit}")

