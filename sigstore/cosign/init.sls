# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import cosign with context %}

include:
  {%- if cosign.enabled %}
  - .install
  {%- elif not cosign.enabled %}
  - .teardown
  {% endif %}
