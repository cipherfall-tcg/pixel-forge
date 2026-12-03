# Security

Use GitHub's private vulnerability reporting for security-sensitive reports.
Image parsers and subprocess dependencies are updated through reviewed lockfile
changes. Conversion workers do not need network access and only operate on local
files selected by the user. SVG support is intended for trusted, generated artwork;
this application is not a hardened renderer for arbitrary hostile SVG documents.

Do not send private artwork or credentials in a public issue. Release publication
runs only for version tags and only after all required native jobs pass.
