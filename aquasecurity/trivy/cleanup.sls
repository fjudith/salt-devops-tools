# -*- coding: utf-8 -*-
# vim: ft=jinja
{#- trivy is installed from the GitHub release packages (see install.sls). The
    aquasecurity.github.io/trivy-repo apt/yum repository lagged behind the
    releases, so the pinned version was never installed: remove the repository
    set up by earlier versions of this state. #}
{%- if grains['os_family']|lower in ('debian',) %}
trivy-repo-cleanup:
  file.absent:
    - names:
      - /etc/apt/sources.list.d/trivy.list
      - /etc/apt/keyrings/trivy-archive-keyring.gpg
{%- elif grains['os_family']|lower in ('redhat',) %}
trivy-repo-cleanup:
  pkgrepo.absent:
    - name: trivy
{%- endif %}
