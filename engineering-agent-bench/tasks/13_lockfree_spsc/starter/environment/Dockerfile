FROM gcc:14.3.0@sha256:bc45a829296c3536895886256810331482b2d24f02f2c6da5183c94056ad0346

RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* && ln -s /usr/bin/python3 /usr/local/bin/python
WORKDIR /workspace
COPY . .
RUN cc -std=c11 -Wall -Wextra -Werror public_tests/test_public.c -I. -o /tmp/spsc-test && /tmp/spsc-test
CMD ["sh", "-c", "cc -std=c11 -Wall -Wextra -Werror public_tests/test_public.c -I. -o /tmp/spsc-test && /tmp/spsc-test"]
