# Lambda container image for the prediction endpoints. One image, two
# functions (predict, dashboard-predict) -- they differ only by which
# handler is invoked, set per-function via --image-config at create time
# (see deploy.sh), so we don't build/push two near-identical images.
FROM public.ecr.aws/lambda/python:3.12

# ML deps first so this (large, slow) layer only rebuilds when
# requirements.txt changes, not on every code/model change.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Shared prediction logic + trained model artifacts (staged into ./_lib by
# deploy.sh, copied from frontend/api/_lib -- not duplicated in source
# control) and the backend.ml.models.registry pickle-compat shim the model
# artifacts need at unpickling time (staged into ./backend the same way).
COPY _lib ${LAMBDA_TASK_ROOT}/_lib
COPY backend ${LAMBDA_TASK_ROOT}/backend
COPY handler.py ${LAMBDA_TASK_ROOT}

# Overridden per-function via --image-config Command=[...] in deploy.sh.
CMD ["handler.predict"]
