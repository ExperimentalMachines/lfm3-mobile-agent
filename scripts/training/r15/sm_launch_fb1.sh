#!/bin/bash
# Launch FB1 on SageMaker (scripts/training/r15/sm_fb1.sh): channels code + fb1in (data/round16/rows_fb1/rows.parquet).
# Account id and role are read at run time (not stored in the repo).
# usage: R9_BUCKET=<bucket> sm_launch_fb1.sh <job> smoke|full [max_hours]
set -euo pipefail
JOB=$1; MODE=$2; HOURS=${3:-2}
B=${R9_BUCKET:?set R9_BUCKET}; R=${R9_REGION:-us-west-2}; INST=${R9_INSTANCE:-ml.g6.2xlarge}
export AWS_PAGER=""
cd "$(dirname "$0")/../../.."
ACCT=$(aws sts get-caller-identity --query Account --output text)
CODE=$(mktemp -d)
cp scripts/training/r15/sm_fb1.sh train/sft_vlm.py train/agent_format.py $CODE/
aws s3 sync --delete --only-show-errors $CODE s3://$B/fb1/code/$JOB/
rm -rf $CODE
aws s3 cp --only-show-errors data/round16/rows_fb1/rows.parquet s3://$B/fb1/in/rows.parquet
SPEC=$(mktemp)
cat > $SPEC <<JSON
{
 "TrainingJobName": "$JOB",
 "RoleArn": "arn:aws:iam::${ACCT}:role/lfm3-sagemaker-r7",
 "AlgorithmSpecification": {"TrainingImage": "763104351884.dkr.ecr.${R}.amazonaws.com/pytorch-training:2.10.0-gpu-py313-cu130-ubuntu22.04-sagemaker-v2.0",
   "TrainingInputMode": "File", "ContainerEntrypoint": ["bash"], "ContainerArguments": ["/opt/ml/input/data/code/sm_fb1.sh"]},
 "InputDataConfig": [{"ChannelName": "code", "DataSource": {"S3DataSource": {"S3DataType": "S3Prefix", "S3Uri": "s3://${B}/fb1/code/${JOB}/", "S3DataDistributionType": "FullyReplicated"}}},
                 {"ChannelName": "fb1in", "DataSource": {"S3DataSource": {"S3DataType": "S3Prefix", "S3Uri": "s3://${B}/fb1/in/", "S3DataDistributionType": "FullyReplicated"}}}],
 "OutputDataConfig": {"S3OutputPath": "s3://${B}/fb1/output/"},
 "ResourceConfig": {"InstanceType": "${INST}", "InstanceCount": 1, "VolumeSizeInGB": 300},
 "StoppingCondition": {"MaxRuntimeInSeconds": $((HOURS * 3600))},
 "CheckpointConfig": {"S3Uri": "s3://${B}/fb1/ckpt/${JOB}/", "LocalPath": "/opt/ml/checkpoints"},
 "Environment": {"FB1_MODE": "$MODE"},
 "Tags": [{"Key": "project", "Value": "lfm3"}]
}
JSON
aws sagemaker create-training-job --region $R --cli-input-json file://$SPEC --query TrainingJobArn --output text | sed -E 's/[0-9]{12}/<acct>/'
rm -f $SPEC
