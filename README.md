# Solution of Lab *Data Quality Monitoring*

This repository contains solution of the lab *Data Quality Monitoring* from https://mimuw.edu.pl/~stawicki/DZD/. The task consists of two parts. Description of scripts/solution to each task is presented below.

## Setup

To create a venv and install requirements run:

```bash
./setup.sh
```

The venv is created from Python 3.12 due to problems in running the Great Expectations package from higher Python versions.

To download the data, run:

```bash
python download_data.py
```

## Part 1 (Data Quality Validation)
In this part of the task, we introduce disturbances/errors in the data and later use the Great Expectations library to generate a report detecting introduced errors. The solution can be run by (it's important to first download the data using `download_data.py`):

```bash
python data_quality_validation/disturb_and_generate_report.py
```

## Part 2 (Data Monitoring Service)
In this part of the task, we create a service, where new batches of data can be uploaded via API. After a new data batch is sent, it is first validated before adding to the database. To test the functionality of the service, run:

```bash
python data_monitoring/data_upload_with_monitoring.py \
  --db data_monitoring/trips.db \
  --host 127.0.0.1 \
  --port 8000
```

When the API service is running, an example of adding new data can be tested by running:

```bash
curl -X POST -F "file=@data/sample_batch/sample_batch.csv" http://127.0.0.1:8000/upload
```
