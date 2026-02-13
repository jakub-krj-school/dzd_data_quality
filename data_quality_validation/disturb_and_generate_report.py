import os
import shutil
from pathlib import Path

import great_expectations as gx
import numpy as np
import pandas as pd
from great_expectations.expectations.conditions import Column

fraction_disturbed = 0.01

disturbed_data_path = './data/disturbed'
validation_report_path = os.path.join(disturbed_data_path, 'great_expectations_validation_report.csv')
validation_summary_path = os.path.join(disturbed_data_path, 'great_expectations_validation_summary.csv')

expected_columns = [
    'VendorID',
    'tpep_pickup_datetime',
    'tpep_dropoff_datetime',
    'passenger_count',
    'trip_distance',
    'pickup_longitude',
    'pickup_latitude',
    'RateCodeID',
    'store_and_fwd_flag',
    'dropoff_longitude',
    'dropoff_latitude',
    'payment_type',
    'fare_amount',
    'extra',
    'mta_tax',
    'tip_amount',
    'tolls_amount',
    'improvement_surcharge',
    'total_amount',
]

if os.path.exists(disturbed_data_path):
    shutil.rmtree(Path(disturbed_data_path))

os.mkdir(disturbed_data_path)

context = gx.get_context(mode='ephemeral')
context.variables.progress_bars = {'globally': False}

validation_rows = []

source_files = []
for file in os.listdir('./data'):
    if os.path.isfile(os.path.join('./data', file)):
        source_files.append(file)

for file in sorted(source_files):
    print(f'Generating disturbed file for {file}...')
    df = pd.read_csv(os.path.join('./data', file))
    if 'RatecodeID' in df.columns:
        df = df.rename(columns={'RatecodeID': 'RateCodeID'})

    rows, cols = df.shape

    # replace some values randomly with none
    disturbed = (np.random.sample(size=rows*cols) < fraction_disturbed).reshape([rows, cols])
    print('Replacing with wrong values...')
    df = df.mask(disturbed, np.nan)

    # insert wrong values to store_and_fwd_flag
    disturbed = np.random.sample(size=rows) < fraction_disturbed
    df.loc[disturbed, 'store_and_fwd_flag'] = 'C'

    # change some values to be outside of expected range
    disturbed = np.random.sample(size=rows) < fraction_disturbed
    df.loc[disturbed, 'trip_distance'] *= -1

    # change some integer-valued attributes to have fractional parts
    disturbed = np.random.sample(size=rows) < fraction_disturbed
    df.loc[disturbed, 'passenger_count'] += 0.5

    # swap start date and end date in some rows
    disturbed = np.random.sample(size=rows) < fraction_disturbed
    date_cols = ['tpep_pickup_datetime', 'tpep_dropoff_datetime']
    df.loc[disturbed, date_cols] = df.loc[disturbed, date_cols].to_numpy()[:, ::-1]

    # for "cash" value of `payment_type` set `tip_amount` greater than 0 for some items
    disturbed = np.random.sample(size=rows) < fraction_disturbed
    disturbed = (disturbed) & (df['payment_type'] == 2)
    df.loc[disturbed, 'tip_amount'] += 0.1

    # add 3 other disturbances of your choice
    disturbed = np.random.sample(size=rows) < fraction_disturbed

    df.loc[disturbed, 'VendorID'] += 0.01
    df.loc[disturbed, 'mta_tax'] *=-1
    df.loc[disturbed, 'total_amount'] *= -1

    df.to_csv(os.path.join(disturbed_data_path, file), index=False)

for file in sorted(os.listdir(disturbed_data_path)):
    disturbed_file_path = os.path.join(disturbed_data_path, file)
    if os.path.isfile(disturbed_file_path) and file.endswith('.csv') and not file.startswith('great_expectations_'):
        print(f'Exploring disturbed file {file}...')
        df = pd.read_csv(disturbed_file_path)

        missing_percent = (df.isna().mean() * 100).sort_values(ascending=False).head(5).round(2)
        print(missing_percent)
        print('store_and_fwd_flag values:', sorted(df['store_and_fwd_flag'].dropna().astype(str).unique().tolist()))
        print('trip_distance min:', df['trip_distance'].min())
        print('total_amount min:', df['total_amount'].min())

        validation_df = df.copy()
        validation_df['tpep_pickup_datetime'] = pd.to_datetime(validation_df['tpep_pickup_datetime'], errors='coerce')
        validation_df['tpep_dropoff_datetime'] = pd.to_datetime(validation_df['tpep_dropoff_datetime'], errors='coerce')

        source_name = f'source_{Path(file).stem.replace("-", "_")}'
        asset_name = f'asset_{Path(file).stem.replace("-", "_")}'
        data_source = context.data_sources.add_pandas(name=source_name)
        data_asset = data_source.add_dataframe_asset(name=asset_name)
        batch_definition = data_asset.add_batch_definition_whole_dataframe(name='whole_dataframe')
        batch = batch_definition.get_batch(batch_parameters={'dataframe': validation_df})

        expectations = [
            gx.expectations.ExpectTableColumnCountToEqual(value=len(expected_columns), severity='critical'),
            gx.expectations.ExpectTableColumnsToMatchOrderedList(column_list=expected_columns, severity='critical'),
            gx.expectations.ExpectColumnValuesToBeInTypeList(
                column='tpep_pickup_datetime',
                type_list=['datetime64[ns]'],
                severity='critical',
            ),
            gx.expectations.ExpectColumnValuesToBeInTypeList(
                column='tpep_dropoff_datetime',
                type_list=['datetime64[ns]'],
                severity='critical',
            ),
            gx.expectations.ExpectColumnValuesToNotBeNull(column='VendorID', severity='critical'),
            gx.expectations.ExpectColumnValuesToNotBeNull(column='trip_distance', severity='critical'),
            gx.expectations.ExpectColumnValuesToBeInSet(column='VendorID', value_set=[1, 2], severity='warning'),
            gx.expectations.ExpectColumnValuesToBeInSet(column='store_and_fwd_flag', value_set=['Y', 'N'], severity='warning'),
            gx.expectations.ExpectColumnValuesToBeInSet(column='payment_type', value_set=[1, 2, 3, 4, 5, 6], severity='warning'),
            gx.expectations.ExpectColumnValuesToBeBetween(column='trip_distance', min_value=0, severity='critical'),
            gx.expectations.ExpectColumnValuesToBeInSet(
                column='passenger_count',
                value_set=list(range(0, 10)),
                severity='warning',
            ),
            gx.expectations.ExpectColumnPairValuesAToBeGreaterThanB(
                column_A='tpep_dropoff_datetime',
                column_B='tpep_pickup_datetime',
                or_equal=True,
                ignore_row_if='either_value_is_missing',
                severity='warning',
            ),
            gx.expectations.ExpectColumnValuesToBeBetween(
                column='tip_amount',
                min_value=0,
                max_value=0,
                row_condition=Column('payment_type') == 2,
                severity='warning',
            ),
            gx.expectations.ExpectColumnValuesToBeBetween(column='mta_tax', min_value=0, severity='warning'),
            gx.expectations.ExpectColumnValuesToBeBetween(column='total_amount', min_value=0, severity='critical'),
        ]

        print('Validating with Great Expectations...')
        for expectation in expectations:
            result = batch.validate(expectation)
            result_dict = result.to_json_dict()
            result_values = result_dict.get('result', {})

            unexpected_count = result_values.get('unexpected_count', 0)
            if unexpected_count is None:
                unexpected_count = 0

            unexpected_percent = result_values.get('unexpected_percent_total')
            if unexpected_percent is None:
                unexpected_percent = result_values.get('unexpected_percent')
            if unexpected_percent is None:
                unexpected_percent = 0.0

            threshold_severity = 'low'
            if unexpected_percent >= 5:
                threshold_severity = 'high'
            elif unexpected_percent >= 1:
                threshold_severity = 'medium'

            validation_rows.append(
                {
                    'file': file,
                    'expectation': result.expectation_config.type,
                    'configured_severity': result.expectation_config.severity,
                    'success': result.success,
                    'unexpected_count': unexpected_count,
                    'unexpected_percent_total': round(unexpected_percent, 4),
                    'threshold_severity': threshold_severity,
                }
            )

            print(
                f"{result.expectation_config.type}: success={result.success}, "
                f"unexpected_count={unexpected_count}, "
                f"unexpected_percent_total={round(unexpected_percent, 2)}%, "
                f"threshold_severity={threshold_severity}"
            )

validation_report = pd.DataFrame(validation_rows)
validation_report.to_csv(validation_report_path, index=False)

validation_summary = (
    validation_report.groupby(['file', 'success'])
    .size()
    .unstack(fill_value=0)
    .rename(columns={True: 'rules_passed', False: 'rules_failed'})
    .reset_index()
)
validation_summary.to_csv(validation_summary_path, index=False)

print('Validation report saved to', validation_report_path)
print('Validation summary saved to', validation_summary_path)
print(validation_summary)
