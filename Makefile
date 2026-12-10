.PHONY: install run test dashboard docker-build docker-run

install:
	python -m pip install -r requirements.txt

run:
	python -m pipeline

test:
	python -m pytest tests/ -v

dashboard:
	python -m streamlit run dashboard/app.py

docker-build:
	docker build -t civicpulse-analytics:0.1.0 .

docker-run:
	docker run --rm civicpulse-analytics:0.1.0