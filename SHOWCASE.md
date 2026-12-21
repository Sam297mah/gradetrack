# GradeTrack teaching demo on Render

Branch: `jarvis/render-demo-20261221`; install requirements, then run
`python -m uvicorn showcase:app --host 0.0.0.0 --port $PORT`. Health: `/health`.
The normal application entry point is unchanged. Do not run setup.py or migrate.py.
On /login, the admin, teacher and student demo sign-ins are public. Use only invented
student information. The ready-made demo has four simulated pupils, two subjects
and 24 example grades. All writes affect a separate, temporary server SQLite file;
it is never a local student database. The demo does not accept an external DATABASE_URL.
Deletes are disabled. Free web services can lose changes after idle spin-down/restart.
Do not put real student files, accounts, secrets or DBs in this repository.
Optional: configure GRADETRACK_OWNER_LOGIN (not demo_*) and GRADETRACK_OWNER_BCRYPT
as private Render environment variables. These allow the owner to use a separate
credential for the same synthetic admin. Never share the owner's private sign-in.
