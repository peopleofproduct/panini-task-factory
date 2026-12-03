FROM {{node_image}}

# zod pins pnpm {{pnpm_version}} via package.json `packageManager`; activate via corepack.
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable && corepack prepare pnpm@{{pnpm_version}} --activate

WORKDIR {{workdir}}
RUN git clone {{repo_url}} . \
 && git checkout {{base_commit}} \
 && git rev-parse HEAD | grep -q {{base_commit}}

RUN {{install_cmd}} && {{build_cmd}}

# Feature tests are deliberately NOT in this image — Harbor copies tests/ in
# at verify time (agent-image-test-leak). The test toolchain already ships
# with the repo's devDependencies installed above, so the verifier installs
# nothing at run time.
