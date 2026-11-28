# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import githubcli with context %}

include:
  - .cleanup
  {%- if githubcli.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
