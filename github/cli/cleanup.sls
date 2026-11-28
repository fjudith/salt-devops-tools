# -*- coding: utf-8 -*-
# vim: ft=jinja

{#- gh is installed from the GitHub release packages (see install.sls). The
    cli.github.com apt/yum repository only served the latest build, so an exact
    pin broke at every upstream release: remove the repository set up by
    earlier versions of this state. #}
{%- if grains['os_family']|lower in ('debian',) %}
githubcli-repo-cleanup:
  file.absent:
    - names:
      - /etc/apt/sources.list.d/githubcli.list
      - /etc/apt/keyrings/githubcli-archive-keyring.gpg
{%- elif grains['os_family']|lower in ('redhat',) %}
githubcli-repo-cleanup:
  pkgrepo.absent:
    - name: githubcli
{%- endif %}
