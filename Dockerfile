FROM apify/actor-python:3.13

# Copy our source code, including __main__.py for async support
COPY --chown=myuser:myuser src/ /usr/src/app/src/
COPY --chown=myuser:myuser requirements.txt /usr/src/app/requirements.txt

# Install dependencies
RUN pip install --no-cache-dir -r /usr/src/app/requirements.txt
