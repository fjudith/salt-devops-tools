# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import cosign with context %}

{#- Detect architecture #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch == 'x86_64' %}
  {% set bin_arch = 'amd64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set bin_arch = 'arm64' %}
{% endif %}

{% if bin_arch is not defined %}
cosign-unsupported-architecture:
  test.fail_without_changes:
    - name: "cosign supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}

cosign-binary:
  file.managed:
    - name: /usr/local/cosign/{{ cosign.version }}/cosign
    - source: https://github.com/sigstore/cosign/releases/download/v{{ cosign.version }}/cosign-linux-{{ bin_arch }}
    - source_hash: https://github.com/sigstore/cosign/releases/download/v{{ cosign.version }}/cosign_checksums.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0755'
    - unless: ls /usr/local/cosign/{{ cosign.version }}/cosign

cosign:
  file.symlink:
    - name: /usr/local/bin/cosign
    - target: /usr/local/cosign/{{ cosign.version }}/cosign
    - mode: '0755'

cosign-completion:
  cmd.run:
    - require:
      - file: cosign
    - name: /usr/local/bin/cosign completion bash > /etc/bash_completion.d/cosign
    - unless: test -s /etc/bash_completion.d/cosign && test "$(stat -c %Y /etc/bash_completion.d/cosign)" -ge "$(stat -c %Y /usr/local/bin/cosign)"
{% endif %}
