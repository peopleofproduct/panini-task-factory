FROM node:24@sha256:cc20f01f0ea153efb1ec65804424f45637920784bba93874171d228c386fcb5f

# zod pins pnpm 10.12.1 via package.json `packageManager`; activate via corepack.
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable && corepack prepare pnpm@10.12.1 --activate

WORKDIR /app
RUN git clone https://github.com/colinhacks/zod . \
 && git checkout e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653 \
 && git rev-parse HEAD | grep -q e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653

RUN pnpm install --frozen-lockfile && pnpm build

# Feature tests are deliberately NOT in this image — Harbor copies tests/ in
# at verify time (agent-image-test-leak). vitest + typescript already ship
# with the repo's devDependencies installed above, so the verifier installs
# nothing at run time.
