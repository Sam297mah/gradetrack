# Scoped existing-account sign-in (staged, not published)

Keep the current entrypoint `showcase:app`. The unconfigured default is today's synthetic demo.

For authorized access on the same service, set `GRADETRACK_AUTH_MODE=existing` and set `GRADETRACK_EXISTING_AUTH_JSON` as a **server-only secret environment variable**. The JSON object maps approved role slots (student, student2, student3, student4, teacher, admin) to objects with exactly the keys `login` and `verifier`. Example shape only, with deliberately invalid placeholders:

```json
{"teacher":{"login":"AUTHORIZED_EXISTING_LOGIN","verifier":"NATIVE_STORED_VERIFIER"}}
```

Use GradeTrack native bcrypt, standard Werkzeug scrypt or Werkzeug PBKDF2-SHA256 verifier for the exact case-sensitive username. Confirm that the chosen slot matches the account's existing local role and that the account owner authorized access. Configure only approved slots. Never put actual verifier strings or passwords in Git, chat, test code, command history or this document.

The old login and password authenticate into that same **synthetic hosted actor**. This preserves the actor ID, demo materials, grades, relationships, and configured permissions. No local accounts/profile records/classes/materials/grades are copied. Each verifier maps to only one actor; public demo credentials, previous demo sessions and previous single-owner fallback cannot authenticate in existing mode. An incomplete or invalid mode fails closed.

Keep the current demo storage and deletion restrictions. Before deploying, check for Render-only edits: a free ephemeral SQLite service can lose its existing instance data on restart regardless of the auth-only nature of these patches. These changes were tested on disposable copies, not on a live service.
