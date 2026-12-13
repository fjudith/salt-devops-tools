# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import floci with context %}

{#- Detect architecture #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch == 'x86_64' %}
  {% set bin_arch = 'amd64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set bin_arch = 'arm64' %}
{% endif %}

{% if bin_arch is not defined %}
floci-unsupported-architecture:
  test.fail_without_changes:
    - name: "floci supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}

floci-binary:
  file.managed:
    - name: /usr/local/floci/{{ floci.version }}/floci-aws
    - source: https://github.com/floci-io/floci/releases/download/{{ floci.version }}/floci-aws-linux-{{ bin_arch }}
    - source_hash: https://github.com/floci-io/floci/releases/download/{{ floci.version }}/sha256sums.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0755'
    - unless: ls /usr/local/floci/{{ floci.version }}/floci-aws

floci:
  file.symlink:
    - name: /usr/local/bin/floci-aws
    - target: /usr/local/floci/{{ floci.version }}/floci-aws
    - mode: '0755'
{% endif %}
