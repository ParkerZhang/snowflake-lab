"""Mockito-style tests: mock collaborators, fake the infrastructure."""
from unittest.mock import Mock

import boto3
import pytest
from moto import mock_aws

from etl.jobs import download_from_s3, run_daily_load


def test_notifier_is_mocked(sf_conn, tmp_path):
    """Like Mockito.verify(): assert the collaborator was called."""
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "orders.csv").write_text("id,name,amt\n1,a,1\n")

    notifier = Mock()
    run_daily_load(sf_conn.cursor(), landing, notifier=notifier)

    notifier.send.assert_called_once()
    assert "1 rows loaded" in notifier.send.call_args[0][0]


def test_notifier_on_empty_run(sf_conn, tmp_path):
    landing = tmp_path / "landing"
    landing.mkdir()
    (landing / "e.csv").write_text("id,name,amt\n")

    notifier = Mock()
    run_daily_load(sf_conn.cursor(), landing, notifier=notifier)

    notifier.send.assert_called_once_with("ETL skipped: no input files")


@mock_aws
def test_s3_download_is_mocked(tmp_path):
    """moto = Mockito for AWS: S3 calls hit a fake in-memory bucket."""
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="landing-bucket")
    s3.put_object(
        Bucket="landing-bucket", Key="orders.csv",
        Body=b"id,name,amt\n9,z,3\n",
    )

    dest = download_from_s3("landing-bucket", "orders.csv", tmp_path / "orders.csv")

    assert dest.read_text() == "id,name,amt\n9,z,3\n"


@mock_aws
def test_s3_download_missing_key_raises(tmp_path):
    """Mocked infra still exercises real error paths."""
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="bucket-b")
    with pytest.raises(Exception):
        download_from_s3("bucket-b", "nope.csv", tmp_path / "x.csv")
