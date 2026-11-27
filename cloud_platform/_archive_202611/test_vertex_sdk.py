import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
import vertexai
from vertexai.generative_models import GenerativeModel, Part

vertexai.init(project="shadow-511912", location="europe-west3")

for m_name in ["gemini-1.5-pro-002", "gemini-1.5-flash-002", "gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"]:
    try:
        model = GenerativeModel(m_name)
        res = model.generate_content("Hi from Vertex AI SDK")
        print(f"[SUCCESS] Model {m_name} works on europe-west3: {res.text.strip()[:60]}")
        break
    except Exception as e:
        print(f"[{m_name}] failed on europe-west3: {e}")
