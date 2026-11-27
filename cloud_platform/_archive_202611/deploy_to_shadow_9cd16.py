import subprocess
from pathlib import Path

sql_path = Path(r"C:\Users\User\Desktop\Shadow1\cloud_platform\bigquery_dual_graph_schema.sql")
sql = sql_path.read_text(encoding="utf-8").replace("shadow-511912", "shadow-9cd16")

statements = [s.strip() for s in sql.split(";") if s.strip()]
print(f"Total statements to execute: {len(statements)}")
for idx, s in enumerate(statements, 1):
    # write statement to temp file
    temp_sql = Path(r"C:\Users\User\Desktop\Shadow1\cloud_platform\temp_step.sql")
    temp_sql.write_text(s, encoding="utf-8")
    cmd = f'cmd.exe /c "bq query --use_legacy_sql=false --project_id=shadow-9cd16 < C:\\Users\\User\\Desktop\\Shadow1\\cloud_platform\\temp_step.sql"'
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if res.returncode == 0:
        print(f"Statement {idx}: OK")
    else:
        print(f"Statement {idx} Error:\n{res.stderr.strip() or res.stdout.strip()}")
    if temp_sql.exists():
        temp_sql.unlink()
