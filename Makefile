# Use the virtual environment when it exists, otherwise the system Python.
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
KAFKA = docker compose --profile kafka
CLIENT = docker compose exec -T clickhouse clickhouse-client --user triage --password triage --database triage

.PHONY: up check generate load classify benchmark test app kafka-up kafka-stream kafka-down

up:            ## start ClickHouse and wait until it is healthy
	docker compose up -d --wait clickhouse

check:         ## print the server version
	$(PYTHON) -m triage.check_connection

generate:      ## regenerate the synthetic CSV (same seed = same file)
	$(PYTHON) -m triage.generate_tickets

load:          ## create the tables and load the CSV
	$(PYTHON) -m triage.load_tickets

classify:      ## score the rules and the TF-IDF model
	$(PYTHON) -m triage.classify

benchmark:     ## download the public dataset and reproduce the 2 query problems
	$(PYTHON) -m triage.benchmark

test:
	$(PYTHON) -m pytest -q

app:
	$(PYTHON) -m streamlit run app.py

# --- optional Kafka part ---
kafka-up:      ## start Kafka, create the topic, then the Kafka table and its view
	$(KAFKA) up -d kafka
	until $(KAFKA) exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
	  --create --if-not-exists --topic tickets 2>/dev/null; do sleep 2; done
	$(CLIENT) --multiquery < sql/03_kafka.sql

kafka-stream:  ## send 1 synthetic ticket per second (Ctrl+C to stop)
	$(PYTHON) -m triage.stream_tickets | $(KAFKA) exec -T kafka \
	  /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic tickets

kafka-down:    ## remove the Kafka table and stop Kafka, tickets are kept
	$(CLIENT) --multiquery --query "DROP VIEW IF EXISTS tickets_kafka_mv; DROP TABLE IF EXISTS tickets_kafka"
	$(KAFKA) stop kafka
