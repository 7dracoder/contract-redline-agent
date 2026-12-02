import os
from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack, aws_bedrock as bedrock, aws_dynamodb as ddb, aws_iam as iam, aws_lambda as lambda_
from constructs import Construct

FAST = "anthropic.claude-haiku-4-5-20251001-v1:0"
STRONG = "anthropic.claude-sonnet-4-5-20250929-v1:0"
BUILD = Path(__file__).resolve().parent.parent / "build" / "lambda"


class RedlineStack(Stack):
    def __init__(self, scope: Construct, id: str, **kw):
        super().__init__(scope, id, **kw)
        # Deploy-time shared key. shortcut: plain Lambda env var; move to Secrets Manager for anything beyond a demo.
        access_key = os.environ.get("ACCESS_KEY", "")
        if not access_key:
            raise ValueError("Set ACCESS_KEY (a long random string) before synth/deploy; the function URL is public.")

        table = ddb.Table(self, "Cache", partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
                          billing_mode=ddb.BillingMode.PAY_PER_REQUEST, time_to_live_attribute="expires_at",
                          removal_policy=RemovalPolicy.DESTROY)

        guardrail = bedrock.CfnGuardrail(
            self, "PiiGuardrail", name="contract-redline-pii", blocked_input_messaging="Blocked by guardrail.",
            blocked_outputs_messaging="Blocked by guardrail.",
            sensitive_information_policy_config=bedrock.CfnGuardrail.SensitiveInformationPolicyConfigProperty(
                pii_entities_config=[
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type=t, action="ANONYMIZE")
                    for t in ("NAME", "EMAIL", "PHONE")
                ]))
        version = bedrock.CfnGuardrailVersion(self, "PiiGuardrailV1", guardrail_identifier=guardrail.attr_guardrail_id)

        fn = lambda_.Function(
            self, "Fn", runtime=lambda_.Runtime.PYTHON_3_13, architecture=lambda_.Architecture.ARM_64,
            handler="app.handler.handler", code=lambda_.Code.from_asset(str(BUILD)),
            memory_size=1024, timeout=Duration.seconds(120),
            environment={
                "PROVIDER": "bedrock", "ACCESS_KEY": access_key, "CACHE_TABLE": table.table_name,
                "GUARDRAIL_ID": guardrail.attr_guardrail_id, "GUARDRAIL_VERSION": version.attr_version,
                "FAST_MODEL_ID": f"us.{FAST}", "STRONG_MODEL_ID": f"us.{STRONG}",
            })
        table.grant_read_write_data(fn)
        # Least privilege: only the two models (via the US inference profile and the foundation models behind it) and this guardrail.
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            resources=[f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/us.{FAST}",
                       f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/us.{STRONG}",
                       f"arn:aws:bedrock:*::foundation-model/{FAST}", f"arn:aws:bedrock:*::foundation-model/{STRONG}"]))
        fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:ApplyGuardrail"], resources=[guardrail.attr_guardrail_arn]))

        url = fn.add_function_url(auth_type=lambda_.FunctionUrlAuthType.NONE)  # public; gated by x-access-key in code
        CfnOutput(self, "Url", value=url.url)
