import aws_cdk as cdk

from stack import RedlineStack

app = cdk.App()
RedlineStack(app, "ContractRedlineAgent")
app.synth()
