# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import buildkit with context %}
{#- Detect architecture -> release asset suffix #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch in ('x86_64', 'amd64') %}
  {% set target = 'amd64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set target = 'arm64' %}
{% endif %}
{% if target is not defined %}
buildkit-unsupported-architecture:
  test.fail_without_changes:
    - name: "buildkit supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}
{% set asset = 'buildkit-v' ~ buildkit.version ~ '.linux-' ~ target ~ '.tar.gz' %}
{% set download_url = buildkit.base_url ~ '/v' ~ buildkit.version ~ '/' ~ asset %}
{% set version_dir = buildkit.install_dir ~ '/versions/' ~ buildkit.version %}
{% set sha256 = (buildkit.sha256 or {}).get(target) %}
include:
  - containerd.containerd
buildkit-archive:
  archive.extracted:
    - name: {{ version_dir }}
    - source: {{ download_url }}
    {%- if sha256 %}
    - source_hash: sha256={{ sha256 }}
    {%- else %}
    # Upstream publishes no checksum file; set containerd:buildkit:sha256:<arch> to verify.
    - skip_verify: true
    {%- endif %}
    - user: root
    - group: root
    - archive_format: tar
    # Archive root is bin/ (buildctl, buildkitd, buildkit-runc, ...), nothing to strip.
    - enforce_toplevel: false
    - unless: test -x {{ version_dir }}/bin/buildkitd
buildkit-buildctl-symlink:
  file.symlink:
    - name: {{ buildkit.bin_dir }}/buildctl
    - target: {{ version_dir }}/bin/buildctl
    - force: true
    - require:
      - archive: buildkit-archive
buildkit-buildkitd-symlink:
  file.symlink:
    - name: {{ buildkit.bin_dir }}/buildkitd
    - target: {{ version_dir }}/bin/buildkitd
    - force: true
    - require:
      - archive: buildkit-archive
buildkit-service-unit:
  file.managed:
    - name: /etc/systemd/system/{{ buildkit.service }}.service
    - user: root
    - group: root
    - mode: '0644'
    - contents: |
        [Unit]
        Description=BuildKit (containerd worker)
        Documentation=https://github.com/moby/buildkit
        After=containerd.service
        Requires=containerd.service

        [Service]
        Type=simple
        ExecStart={{ buildkit.bin_dir }}/buildkitd --oci-worker=false --containerd-worker=true --containerd-worker-namespace={{ buildkit.namespace }} --addr unix:///run/buildkit/buildkitd.sock
        Restart=on-failure
        RestartSec=5

        [Install]
        WantedBy=multi-user.target
buildkit-service:
  service.running:
    - name: {{ buildkit.service }}
    - enable: true
    - watch:
      - file: buildkit-service-unit
      - file: buildkit-buildctl-symlink
      - file: buildkit-buildkitd-symlink
    - require:
      - file: buildkit-service-unit
      - sls: containerd.containerd
{% endif %}
