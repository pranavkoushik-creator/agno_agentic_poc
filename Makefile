.PHONY: setup fetch ingest serve test eval eval-llm
setup:   ; ./setup.sh
fetch:   ; python -m ayurvaidya.ingestion.fetch
ingest:  ; python -m ayurvaidya.ingestion.run
serve:   ; python -m ayurvaidya.app
test:    ; python -m pytest tests -q
eval:    ; python -m ayurvaidya.evals.run
eval-llm:; python -m ayurvaidya.evals.run --llm --n 3
