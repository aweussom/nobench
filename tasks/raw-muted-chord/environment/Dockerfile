# The runners read the two facts below; setup.sh makes the repository from sources/style-engine.
# git clone local/style-engine.git
# checkout ac6544770b1599e2c3a118764a524d56590b5ff1
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git patch && rm -rf /var/lib/apt/lists/*
ADD https://github.com/aweussom/nobench.git#main:sources/style-engine /app
WORKDIR /app
