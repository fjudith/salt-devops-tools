# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import trivy with context %}
{#- Detect architecture -> release asset arch suffix #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch in ('x86_64', 'amd64') %}
  {% set bin_arch = '64bit' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set bin_arch = 'ARM64' %}
{% endif %}
{% if bin_arch is not defined %}
trivy-unsupported-architecture:
  test.fail_without_changes:
    - name: "trivy supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}
{% set is_redhat = grains['os_family']|lower in ('redhat',) %}
{% set pkg_ext = 'rpm' if is_redhat else 'deb' %}
{% set release_url = trivy.base_url ~ '/v' ~ trivy.version %}
{% set asset = 'trivy_' ~ trivy.version ~ '_Linux-' ~ bin_arch ~ '.' ~ pkg_ext %}
{% set package_file = trivy.install_dir ~ '/' ~ trivy.version ~ '/' ~ asset %}
trivy-package-file:
  file.managed:
    - name: {{ package_file }}
    - source: {{ release_url }}/{{ asset }}
    - source_hash: {{ release_url }}/trivy_{{ trivy.version }}_checksums.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0644'
trivy-packages:
  pkg.installed:
    - sources:
      - trivy: {{ package_file }}
    - require:
      - file: trivy-package-file
    {#- With a local `sources` path Salt reads the package file before deciding,
        so skip when the pinned version is already installed. #}
    {%- if is_redhat %}
    - unless: rpm -q --qf '%{VERSION}' trivy 2>/dev/null | grep -qxF '{{ trivy.version }}'
    {%- else %}
    - unless: dpkg-query -W -f='${Version}' trivy 2>/dev/null | grep -qxF '{{ trivy.version }}'
    {%- endif %}
{% endif %}
