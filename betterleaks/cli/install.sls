# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import betterleaks with context %}
{#- Detect architecture -> release asset suffix #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch in ('x86_64', 'amd64') %}
  {% set bin_arch = 'x64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set bin_arch = 'arm64' %}
{% endif %}
{% if bin_arch is not defined %}
betterleaks-unsupported-architecture:
  test.fail_without_changes:
    - name: "betterleaks supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}
{% set release_url = betterleaks.base_url ~ '/v' ~ betterleaks.version %}
{% set version_dir = betterleaks.install_dir ~ '/' ~ betterleaks.version %}
betterleaks-archive:
  archive.extracted:
    - name: {{ version_dir }}
    - source: {{ release_url }}/betterleaks_{{ betterleaks.version }}_linux_{{ bin_arch }}.tar.gz
    - source_hash: {{ release_url }}/checksums.txt
    - user: root
    - group: root
    - archive_format: tar
    - enforce_toplevel: false
    - unless: test -x {{ version_dir }}/betterleaks
betterleaks:
  file.symlink:
    - name: {{ betterleaks.bin_dir }}/betterleaks
    - target: {{ version_dir }}/betterleaks
    - force: true
    - require:
      - archive: betterleaks-archive
{% endif %}
