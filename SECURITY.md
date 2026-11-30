# Security policy

Please report vulnerabilities privately through GitHub's "Report a vulnerability" feature on this
repository rather than opening a public issue.

Design notes: secrets come from environment variables only; the API supports key auth and rate
limiting; uploaded documents are treated as untrusted data (delimited in prompts, size/type limited);
quiz answers are never sent to clients before grading.
