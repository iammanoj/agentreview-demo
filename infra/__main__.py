"""Pulumi infrastructure stack for AgentReview on AWS."""

import pulumi
import pulumi_aws as aws

# Configuration
config = pulumi.Config()
project_name = "agentreview"
environment = config.get("environment") or "dev"

# ─── S3: Code artifacts and review history storage ───

artifacts_bucket = aws.s3.Bucket(
    f"{project_name}-artifacts",
    bucket=f"{project_name}-artifacts-{environment}",
    versioning=aws.s3.BucketVersioningArgs(
        enabled=True,
    ),
    tags={"Project": project_name, "Environment": environment},
)

# ─── DynamoDB: Review history records ───

reviews_table = aws.dynamodb.Table(
    f"{project_name}-reviews",
    name=f"{project_name}-reviews-{environment}",
    billing_mode="PAY_PER_REQUEST",
    hash_key="review_id",
    range_key="timestamp",
    attributes=[
        aws.dynamodb.TableAttributeArgs(name="review_id", type="S"),
        aws.dynamodb.TableAttributeArgs(name="timestamp", type="S"),
        aws.dynamodb.TableAttributeArgs(name="pr_url", type="S"),
    ],
    global_secondary_indexes=[
        aws.dynamodb.TableGlobalSecondaryIndexArgs(
            name="pr-url-index",
            hash_key="pr_url",
            range_key="timestamp",
            projection_type="ALL",
        ),
    ],
    tags={"Project": project_name, "Environment": environment},
)

# ─── IAM: Lambda execution role ───

lambda_role = aws.iam.Role(
    f"{project_name}-lambda-role",
    assume_role_policy="""{
        "Version": "2012-10-17",
        "Statement": [{
            "Action": "sts:AssumeRole",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Effect": "Allow"
        }]
    }""",
    tags={"Project": project_name},
)

# Attach policies for Lambda, DynamoDB, S3, Bedrock
for policy_arn in [
    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    "arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess",
    "arn:aws:iam::aws:policy/AmazonS3FullAccess",
    "arn:aws:iam::aws:policy/AmazonBedrockFullAccess",
]:
    aws.iam.RolePolicyAttachment(
        f"{project_name}-lambda-{policy_arn.split('/')[-1]}",
        role=lambda_role.name,
        policy_arn=policy_arn,
    )

# ─── Lambda: Agent execution functions ───

reviewer_lambda = aws.lambda_.Function(
    f"{project_name}-reviewer",
    function_name=f"{project_name}-reviewer-{environment}",
    runtime="python3.12",
    handler="handler.lambda_handler",
    role=lambda_role.arn,
    timeout=300,
    memory_size=512,
    environment=aws.lambda_.FunctionEnvironmentArgs(
        variables={
            "ANTHROPIC_API_KEY_PARAM": f"/{project_name}/anthropic-api-key",
            "REVIEWS_TABLE": reviews_table.name,
            "ARTIFACTS_BUCKET": artifacts_bucket.id,
        },
    ),
    code=pulumi.AssetArchive({
        ".": pulumi.FileArchive("../agents"),
    }),
    tags={"Project": project_name, "Agent": "reviewer"},
)

fixer_lambda = aws.lambda_.Function(
    f"{project_name}-fixer",
    function_name=f"{project_name}-fixer-{environment}",
    runtime="python3.12",
    handler="handler.lambda_handler",
    role=lambda_role.arn,
    timeout=300,
    memory_size=512,
    environment=aws.lambda_.FunctionEnvironmentArgs(
        variables={
            "ANTHROPIC_API_KEY_PARAM": f"/{project_name}/anthropic-api-key",
            "REVIEWS_TABLE": reviews_table.name,
            "ARTIFACTS_BUCKET": artifacts_bucket.id,
        },
    ),
    code=pulumi.AssetArchive({
        ".": pulumi.FileArchive("../agents"),
    }),
    tags={"Project": project_name, "Agent": "fixer"},
)

release_notes_lambda = aws.lambda_.Function(
    f"{project_name}-release-notes",
    function_name=f"{project_name}-release-notes-{environment}",
    runtime="python3.12",
    handler="handler.lambda_handler",
    role=lambda_role.arn,
    timeout=120,
    memory_size=256,
    environment=aws.lambda_.FunctionEnvironmentArgs(
        variables={
            "ANTHROPIC_API_KEY_PARAM": f"/{project_name}/anthropic-api-key",
            "REVIEWS_TABLE": reviews_table.name,
        },
    ),
    code=pulumi.AssetArchive({
        ".": pulumi.FileArchive("../agents"),
    }),
    tags={"Project": project_name, "Agent": "release-notes"},
)

# ─── API Gateway: REST API ───

api = aws.apigateway.RestApi(
    f"{project_name}-api",
    name=f"{project_name}-api-{environment}",
    description="AgentReview API — multi-agent PR reviewer",
)

# /review resource
review_resource = aws.apigateway.Resource(
    f"{project_name}-review-resource",
    rest_api=api.id,
    parent_id=api.root_resource_id,
    path_part="review",
)

# POST /review → Reviewer Lambda
review_method = aws.apigateway.Method(
    f"{project_name}-review-method",
    rest_api=api.id,
    resource_id=review_resource.id,
    http_method="POST",
    authorization="NONE",
)

review_integration = aws.apigateway.Integration(
    f"{project_name}-review-integration",
    rest_api=api.id,
    resource_id=review_resource.id,
    http_method=review_method.http_method,
    integration_http_method="POST",
    type="AWS_PROXY",
    uri=reviewer_lambda.invoke_arn,
)

# Deploy API
api_deployment = aws.apigateway.Deployment(
    f"{project_name}-api-deployment",
    rest_api=api.id,
    opts=pulumi.ResourceOptions(depends_on=[review_integration]),
)

api_stage = aws.apigateway.Stage(
    f"{project_name}-api-stage",
    rest_api=api.id,
    deployment=api_deployment.id,
    stage_name=environment,
)

# Lambda permissions for API Gateway
aws.lambda_.Permission(
    f"{project_name}-reviewer-api-permission",
    action="lambda:InvokeFunction",
    function=reviewer_lambda.name,
    principal="apigateway.amazonaws.com",
    source_arn=api.execution_arn.apply(lambda arn: f"{arn}/*/*"),
)

# ─── Outputs ───

pulumi.export("api_url", api_stage.invoke_url.apply(lambda url: f"{url}/review"))
pulumi.export("artifacts_bucket", artifacts_bucket.id)
pulumi.export("reviews_table", reviews_table.name)
pulumi.export("reviewer_lambda", reviewer_lambda.arn)
pulumi.export("fixer_lambda", fixer_lambda.arn)
pulumi.export("release_notes_lambda", release_notes_lambda.arn)
