# Project target for refreshing recordings by hand (not a template layer). The base Makefile
# includes mk/*.mk.
# The owner runs it, never an agent: the key stays in the git-ignored backend/.env and only this
# recipe reads that one line. It is not part of `make check`.

.PHONY: record-overpass

record-overpass: ## Owner runs it; reads OVERPASS_CH_KEY from backend/.env; refreshes the Overpass recordings
	@key=$$(grep '^OVERPASS_CH_KEY=' backend/.env 2>/dev/null | cut -d= -f2- | tr -d '\r[:space:]' || true); \
	if [ -z "$$key" ]; then \
	  echo "Add the line OVERPASS_CH_KEY=<your Overpass.ch key> to backend/.env, then run again."; \
	  exit 1; \
	fi; \
	OVERPASS_CH_KEY="$$key" uv --directory backend run --locked --extra db --extra maf pytest tests/sources -m live -k overpass
