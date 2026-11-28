# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import githubcli with context %}

{#- Detect architecture -> release asset arch suffix #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch in ('x86_64', 'amd64') %}
  {% set bin_arch = 'amd64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set bin_arch = 'arm64' %}
{% endif %}

{% if bin_arch is not defined %}
githubcli-unsupported-architecture:
  test.fail_without_changes:
    - name: "gh supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}

{% set is_redhat = grains['os_family']|lower in ('redhat',) %}
{% set pkg_ext = 'rpm' if is_redhat else 'deb' %}
{% set release_url = githubcli.base_url ~ '/v' ~ githubcli.version %}
{% set asset = 'gh_' ~ githubcli.version ~ '_linux_' ~ bin_arch ~ '.' ~ pkg_ext %}
{% set package_file = githubcli.install_dir ~ '/' ~ githubcli.version ~ '/' ~ asset %}

githubcli-package-file:
  file.managed:
    - name: {{ package_file }}
    - source: {{ release_url }}/{{ asset }}
    - source_hash: {{ release_url }}/gh_{{ githubcli.version }}_checksums.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0644'

githubcli-packages:
  pkg.installed:
    - sources:
      - gh: {{ package_file }}
    - require:
      - file: githubcli-package-file
    {#- With a local `sources` path Salt reads the package file before deciding,
        so skip when the pinned version is already installed. #}
    {%- if is_redhat %}
    - unless: rpm -q --qf '%{VERSION}' gh 2>/dev/null | grep -qxF '{{ githubcli.version }}'
    {%- else %}
    - unless: dpkg-query -W -f='${Version}' gh 2>/dev/null | grep -qxF '{{ githubcli.version }}'
    {%- endif %}

{% endif %}
