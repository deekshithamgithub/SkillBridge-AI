from app.extractor import extract_skills
from app.matcher import rank_jobs, skills_to_learn_first

resume = """
Final-year CS student. Built projects using Python, Pandas, NumPy and SQL.
Familiar with sklearn, Git/GitHub and basic ML. Good communication.
"""

skills = extract_skills(resume)
print("Detected skills:", sorted(skills), "\n")

top = rank_jobs(skills, top_n=3)
for job in top:
    print(f"{job['title']}: {job['match_percent']}% match")
    print("   have   :", job["matched_skills"])
    print("   missing:", job["missing_skills"])

print("\nLearn these first:", skills_to_learn_first(top)[:5])