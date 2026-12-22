"""Skill extraction from plain text, using a fixed vocabulary with aliases."""
import re

SKILLS = {
    "Python": ["python"], "Java": ["java"], "C++": ["c++"], "JavaScript": ["javascript"],
    "TypeScript": ["typescript"], "SQL": ["sql", "mysql", "postgresql", "postgres", "sqlite"],
    "HTML/CSS": ["html", "css"], "React": ["react", "react.js", "reactjs"],
    "Node.js": ["node.js", "nodejs"],
    "Machine Learning": ["machine learning", "ml"], "Deep Learning": ["deep learning"],
    "NLP": ["nlp", "natural language processing"], "Computer Vision": ["computer vision"],
    "Generative AI": ["generative ai", "genai", "gen ai"],
    "LLMs": ["llm", "llms", "large language model", "large language models"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
    "AI Agents": ["ai agents", "ai agent", "agentic", "agentic ai"],
    "Prompt Engineering": ["prompt engineering"],
    "LangChain": ["langchain"], "LangGraph": ["langgraph"], "Hugging Face": ["hugging face", "huggingface"],
    "FAISS": ["faiss"], "Vector Databases": ["vector database", "vector databases", "pinecone", "chromadb"],
    "PyTorch": ["pytorch"], "TensorFlow": ["tensorflow"], "Keras": ["keras"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"], "XGBoost": ["xgboost"],
    "Pandas": ["pandas"], "NumPy": ["numpy"], "Matplotlib": ["matplotlib"], "OpenCV": ["opencv"],
    "YOLO": ["yolo", "yolov5", "yolov8"], "Data Analysis": ["data analysis", "data analytics"],
    "Statistics": ["statistics", "statistical"], "Excel": ["excel"], "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"], "Web Scraping": ["web scraping", "scraping", "beautifulsoup", "selenium"],
    "Flask": ["flask"], "FastAPI": ["fastapi"], "Django": ["django"], "Streamlit": ["streamlit"],
    "REST APIs": ["rest api", "rest apis", "restful"], "Git": ["git", "github"], "Docker": ["docker"],
    "Kubernetes": ["kubernetes"], "AWS": ["aws"], "Azure": ["azure"], "GCP": ["gcp", "google cloud"],
    "Linux": ["linux"], "MongoDB": ["mongodb"], "Spark": ["spark", "pyspark"], "Kafka": ["kafka"],
    "Airflow": ["airflow"], "MLOps": ["mlops", "mlflow"],
}

# The lookarounds stop "java" matching "javascript" and "sql" matching "nosql".
_PATTERNS = {
    name: re.compile(r"(?<![\w+#])(?:" + "|".join(re.escape(a) for a in aliases) + r")(?![\w+#])", re.I)
    for name, aliases in SKILLS.items()
}


def extract_skills(text):
    return [name for name, pattern in _PATTERNS.items() if pattern.search(text or "")]
