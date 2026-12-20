# Deploying on AWS (Amplify + Step Functions + Lambda)

```
Browser -> Amplify (static pages) -> Django + SQLite (your server) -> Step Functions (Express) -> Lambda x2 -> SNS
```

Django stays the owner of the data (SQLite). Only the seating computation moves to AWS.

## 1. Deploy Lambda + Step Functions (SAM)
Prereqs: AWS CLI configured, [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html).
```bash
sam build -t aws/template.yaml
sam deploy --guided -t aws/template.yaml      # stack name e.g. shaadi-seating; NotifyEmail optional
```
Note the outputs `StateMachineArn` and `DjangoInvokePolicyArn`.

## 2. Run Django somewhere with a persistent disk
SQLite is a file, so Django must run on a host that keeps its disk (EC2, Lightsail, a VM). Lambda or
App Runner would lose the file. Serve it over **HTTPS** (Amplify pages are HTTPS, so browsers block
plain-HTTP API calls).
```bash
pip install -r requirements.txt -r requirements-aws.txt
export SOLVER_STATE_MACHINE_ARN=<StateMachineArn>
export AWS_DEFAULT_REGION=<region>
export SQLITE_PATH=/var/data/db.sqlite3          # on the persistent disk
export DJANGO_SECRET_KEY=<random> DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS=api.yourdomain.com
export CORS_ALLOWED_ORIGINS=https://main.<appid>.amplifyapp.com
python manage.py migrate && python manage.py seed
gunicorn config.wsgi   # or: python manage.py runserver 0.0.0.0:8000 for a demo
```
Give the server AWS credentials: attach the managed policy `DjangoInvokePolicyArn` to the EC2 instance
role (or IAM user). It only allows `states:StartSyncExecution` on this one state machine.
If the AWS call fails Django logs it and falls back to the local solver (`SOLVER_FALLBACK_LOCAL=0` disables that).

## 3. Host the pages on Amplify
1. Push this repo to GitHub.
2. Amplify console -> *Create new app* -> *Host web app* -> GitHub -> pick the repo and branch.
3. Amplify reads `amplify.yml`. Add the environment variable `API_BASE_URL=https://api.yourdomain.com`.
4. Deploy. Pages: `/` booking, `/admin-panel/`, `/3d/`.
5. Put the resulting Amplify URL into Django's `CORS_ALLOWED_ORIGINS` (step 2).

## Tests (no AWS account needed)
```bash
python -m unittest solver.tests aws.tests.test_aws -v
```
They run both Lambda handlers, walk `aws/statemachine.asl.json` with the real handler code, and exercise Django's AWS call path with a fake client.

## Limits to know
- Express workflows accept up to 256 KB of input. ~400 guests is roughly 100 KB; far larger halls need Standard workflows + S3.
- Express sync executions can run up to 5 minutes; the solver takes about a second.
