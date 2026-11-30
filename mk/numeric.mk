# Project check for numeric code (not a template layer). The base Makefile includes mk/*.mk.
# Enforces the test-first skill: worked examples in numeric tests (backend: Python; website: Node, with
# its own tests), and no floats in money code.
# PYTHONDONTWRITEBYTECODE keeps Python cache files out of the working tree.

CHECKS += check-numeric check-tools-js
FAST_CHECKS += check-numeric check-tools-js

.PHONY: check-numeric check-tools-js

check-numeric: ## Numeric tests (backend and website) state their Working and Source; money code and money contract fields use no float
	PYTHONDONTWRITEBYTECODE=1 $(TOOLS_PYTHON) tools/check_numeric_tests.py
	node --test tools/check-numeric-tests.test.mjs
	node tools/check-numeric-tests.mjs

# The scripts in tools/ are plain Node, so they use the website's own Prettier and ESLint with tools/eslint.config.mjs.
# Prettier runs inside frontend/ so that its Tailwind plugin resolves; ESLint runs from the repository root so that
# tools/ is inside its base path (files outside the base path are ignored).
check-tools-js: ## tools/*.mjs follow the website's Prettier format and pass ESLint
	cd frontend && node_modules/.bin/prettier --config .prettierrc.json --check '../tools/*.mjs'
	frontend/node_modules/.bin/eslint --max-warnings=0 --config tools/eslint.config.mjs 'tools/*.mjs'
