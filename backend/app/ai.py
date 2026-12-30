import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# skill -> (what to learn, free resources, mini project)
RESOURCES = {
    "python": ("Syntax, functions, OOP, file handling", "Python official tutorial, freeCodeCamp Python course", "a CLI expense tracker"),
    "sql": ("SELECT, JOIN, GROUP BY, subqueries", "SQLBolt, Mode SQL tutorial", "analyze a sales dataset with SQL queries"),
    "pandas": ("DataFrames, cleaning, groupby", "Pandas official getting-started guide, Kaggle Pandas course", "clean and summarize a Kaggle CSV"),
    "numpy": ("Arrays, broadcasting, vector math", "NumPy official quickstart", "implement basic stats from scratch with arrays"),
    "machine learning": ("Regression, classification, evaluation", "Kaggle Intro to ML, Andrew Ng ML course", "a house-price predictor"),
    "deep learning": ("Neural nets, backprop, CNNs", "fast.ai course, Kaggle Deep Learning course", "an image classifier"),
    "scikit-learn": ("Pipelines, model selection, metrics", "scikit-learn user guide", "a model comparison notebook"),
    "pytorch": ("Tensors, autograd, training loops", "PyTorch official tutorials", "train a small classifier"),
    "tensorflow": ("Keras models and training", "TensorFlow official tutorials", "a digit recognizer"),
    "nlp": ("Tokenization, embeddings, text classification", "Hugging Face NLP course", "a sentiment analyzer"),
    "data visualization": ("Charts, dashboards, storytelling", "Matplotlib docs, Kaggle Data Viz course", "a dashboard of a public dataset"),
    "statistics": ("Distributions, hypothesis tests, probability", "Khan Academy Statistics", "an A/B test analysis"),
    "html": ("Semantic tags, forms", "MDN Web Docs, freeCodeCamp", "a personal portfolio page"),
    "css": ("Flexbox, grid, responsive design", "MDN Web Docs, Flexbox Froggy", "a responsive landing page"),
    "javascript": ("ES6, DOM, async/await, fetch", "javascript.info, freeCodeCamp", "a to-do app"),
    "react": ("Components, state, hooks", "React official docs (react.dev)", "a weather app using a public API"),
    "node.js": ("Modules, Express, REST routes", "Node.js docs, The Odin Project", "a notes API"),
    "rest api": ("HTTP methods, status codes, JSON design", "MDN HTTP guide, FastAPI tutorial", "a CRUD API with docs"),
    "fastapi": ("Routes, models, validation", "FastAPI official tutorial", "a bookmarks API"),
    "flask": ("Routes, templates, blueprints", "Flask official tutorial", "a blog app"),
    "django": ("Models, views, admin", "Django official tutorial", "a polls app"),
    "git": ("Commit, branch, merge, pull requests", "Git official book (Pro Git), GitHub Skills", "contribute a small PR to an open-source repo"),
    "docker": ("Images, containers, Dockerfile, compose", "Docker official getting-started", "containerize one of your projects"),
    "kubernetes": ("Pods, deployments, services", "Kubernetes official tutorials", "deploy a container to a local cluster (minikube)"),
    "aws": ("EC2, S3, IAM basics", "AWS Skill Builder free tier courses", "host a static site on S3"),
    "linux": ("Shell, permissions, processes", "Linux Journey, OverTheWire Bandit", "write a backup shell script"),
    "java": ("OOP, collections, exceptions", "Java official tutorials, MOOC.fi Java", "a library management system"),
    "c++": ("Pointers, STL, OOP", "learncpp.com", "a simple bank system"),
    "data structures": ("Arrays, trees, graphs, complexity", "NeetCode roadmap, CS50", "solve 5 problems per topic"),
    "mongodb": ("Documents, queries, indexing", "MongoDB University free courses", "a CRUD app backed by MongoDB"),
    "communication": ("Clear writing and presenting", "Toastmasters-style practice, record yourself", "present a project demo in 5 minutes"),
    "ci/cd": ("Pipelines, automated tests, deploys", "GitHub Actions docs", "auto-test and deploy one of your repos"),
}


def _template_roadmap(job_title, have, missing, weeks=4):
    per_week = -(-len(missing) // (weeks - 1))  # ceiling division
    chunks = [missing[i:i + per_week] for i in range(0, len(missing), per_week)]

    lines = [f"**Roadmap to become a {job_title}**", ""]
    for n, chunk in enumerate(chunks, 1):
        lines.append(f"### Week {n}: {', '.join(chunk)}")
        for skill in chunk:
            topic, res, proj = RESOURCES.get(
                skill,
                (f"Fundamentals of {skill}", "official docs and beginner YouTube tutorials", f"a small project using {skill}"),
            )
            lines.append(f"- **{skill}**: learn {topic}")
            lines.append(f"- Free resources: {res}")
            lines.append(f"- Mini project: {proj}")
        lines.append("")

    lines.append(f"### Week {weeks}: Capstone")
    lines.append(f"- Build one project that combines {', '.join(missing[:4])}")
    lines.append("- Put it on GitHub with a clear README and screenshots")
    lines.append("- Practice explaining it in a 2-minute interview answer")
    lines.append("")
    lines.append("**Resume tip:** list the new skills under a Projects entry, not only in a skills list, and link the GitHub repo.")
    return "\n".join(lines)


def _gemini_roadmap(prompt: str) -> str:
    from google import genai
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    resp = client.models.generate_content(model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash", contents=prompt)
    return resp.text


def make_roadmap(job_title: str, have: list, missing: list, weeks: int = 4) -> str:
    if os.getenv("GEMINI_API_KEY"):
        prompt = f"""You are a career coach for students and freshers in India.

Target role: {job_title}
Skills the person has: {', '.join(have) if have else 'none yet'}
Skills they are missing: {', '.join(missing)}

Create a {weeks}-week learning roadmap.
Rules:
- One section per week titled "Week N: <focus>".
- 3-4 short bullet points per week.
- ONE small portfolio project per week.
- Recommend free resources by name only. Do not invent URLs.
- End with one "Resume tip" line.
- Keep it under 350 words."""
        try:
            return _gemini_roadmap(prompt)
        except Exception as e:
            print("Gemini failed, using built-in roadmap:", e)

    return _template_roadmap(job_title, have, missing, weeks)