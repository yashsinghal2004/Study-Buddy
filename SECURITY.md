# Security policy

Please report vulnerabilities privately through GitHub's "Report a vulnerability" feature on this
repository rather than opening a public issue.

Design notes: secrets come from environment variables only; the API supports key auth and rate
limiting; uploaded documents are treated as untrusted data (delimited in prompts, size/type limited);
quiz answers are never sent to clients before grading.

Browser sessions: the API token lives only in an `httpOnly`, `SameSite=Lax` cookie set by the web app's
server, which proxies API calls and rejects cross-site mutations. Accounts can be deleted by their owner,
which erases all of their data.
