# Security and privacy

Current foundation stores local file paths and metadata in a user-selected or OS-specific application data directory. Do not share that database publicly.

Publishing and external account access are not implemented. Future account credentials must use the operating system keyring; logs must redact secrets. Treat source media and metadata as untrusted, avoid shell interpolation, and enforce authorized media acquisition and publishing.

Report suspected vulnerabilities privately to the repository owner. Do not include credentials or private content in public issues.

Current CLI structured diagnostic events only allow fixed event names and nonnegative integer counts. They omit raw exception strings and source paths. This is not a general-purpose redactor; future logging paths must use safe field schemas. Publishing preview mocks do not publish or access networks.
