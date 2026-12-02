# The whole stack on minikube with live reload: `make tilt-up`, then edit and save.
#
# Tilt builds the api image, applies the dev overlay, forwards the ports and, on every save under
# api/src, copies the file into the running api and worker containers instead of rebuilding.
# The Tilt UI is at http://localhost:10350.

if k8s_context() != 'minikube':
    fail('This Tiltfile only deploys to minikube; the current context is %r.' % k8s_context())

KUBECTL = 'kubectl --context minikube --namespace docchat-dev'

# The API keys reach the cluster from api/.env and never from a file in the repository. Runs
# again whenever api/.env changes.
local_resource('api-keys', cmd='make secrets-dev', deps=['api/.env'], labels=['setup'])

# OBSERVABILITY=1 adds Prometheus and Grafana (deploy/k8s/components/observability).
OBSERVABILITY = os.getenv('OBSERVABILITY', '') == '1'
k8s_yaml(kustomize('deploy/k8s/overlays/dev-observability' if OBSERVABILITY else 'deploy/k8s/overlays/dev'))

docker_build(
    'docchat-api',
    context='api',
    target='dev',
    live_update=[
        # A dependency change needs a new image; anything else is a file copy.
        fall_back_on(['api/pyproject.toml', 'api/uv.lock']),
        sync('api/src', '/app/src'),
    ],
)

# Runs once on `tilt up`, then only when clicked (after writing a migration). Manual, so a code
# save does not re-run it.
k8s_resource(
    'docchat-migrate',
    resource_deps=['docchat-postgres'],
    trigger_mode=TRIGGER_MODE_MANUAL,
    labels=['data'],
)
# Like the migrations: once on `tilt up`, then only when clicked.
k8s_resource(
    'docchat-garage-bootstrap',
    resource_deps=['docchat-garage'],
    trigger_mode=TRIGGER_MODE_MANUAL,
    labels=['data'],
)
k8s_resource(
    'docchat-api',
    port_forwards=['8000:8000'],
    resource_deps=['api-keys', 'docchat-redis', 'docchat-migrate', 'docchat-garage-bootstrap'],
    links=[link('http://localhost:8000/docs', 'Swagger UI')],
    labels=['app'],
)
k8s_resource(
    'docchat-worker',
    resource_deps=['api-keys', 'docchat-redis', 'docchat-migrate', 'docchat-garage-bootstrap'],
    labels=['app'],
)
# 15432 on this machine, clear of a local Postgres on 5432 and of the usual tunnels.
k8s_resource('docchat-postgres', port_forwards=['15432:5432'], labels=['data'])
k8s_resource('docchat-redis', port_forwards=['6379:6379'], labels=['data'])
# 3900: S3, which the browser reaches through download links; 3903: the admin API.
k8s_resource('docchat-garage', port_forwards=['3900:3900', '3903:3903'], labels=['data'])
# Buttons in the UI: they run only when clicked.
local_resource(
    'api-tests',
    cmd='make test',
    trigger_mode=TRIGGER_MODE_MANUAL,
    auto_init=False,
    labels=['verify'],
)
# Signs up demo@example.com (once) and uploads the sample PDF through the API, as the browser
# would; the worker's log shows the ingestion.
local_resource(
    'ingest-sample',
    cmd='make sample',
    trigger_mode=TRIGGER_MODE_MANUAL,
    auto_init=False,
    resource_deps=['docchat-api', 'docchat-worker'],
    labels=['verify'],
)
if OBSERVABILITY:
    k8s_resource('docchat-prometheus', port_forwards=['9090:9090'], labels=['observability'])
    k8s_resource(
        'docchat-grafana',
        port_forwards=['3000:3000'],
        links=[link('http://localhost:3000', 'Grafana')],
        labels=['observability'],
    )
