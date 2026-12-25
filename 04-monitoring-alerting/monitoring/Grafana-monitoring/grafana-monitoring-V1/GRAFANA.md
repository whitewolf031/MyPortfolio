https://api.telegram.org/bot<BOT-TOKEN>/getUpdates

      - name: Telegram (success)
        if: success()
        env:
          TG_TOKEN: ${{ secrets.TG_TOKEN }}
          TG_CHAT_ID: ${{ secrets.TG_CHAT_ID }}
          TG_THREAD: ${{ secrets.TG_DEPLOYS_THREAD }}
        run: |
          TEXT="🟥 PROD · ✅ <b>Deploy muvaffaqiyatli</b>
          📦 ${{ github.repository }} · ${{ github.ref_name }}
          🔖 <code>${GITHUB_SHA::7}</code>
          👤 ${{ github.actor }}
          🔗 <a href=\"${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}\">Pipeline</a>"
          curl -s -X POST "https://api.telegram.org/bot${TG_TOKEN}/sendMessage" \
            -d chat_id="${TG_CHAT_ID}" -d message_thread_id="${TG_THREAD}" \
            -d parse_mode=HTML --data-urlencode text="${TEXT}"

      - name: Telegram (failure)
        if: failure()
        env:
          TG_TOKEN: ${{ secrets.TG_TOKEN }}
          TG_CHAT_ID: ${{ secrets.TG_CHAT_ID }}
          TG_THREAD: ${{ secrets.TG_DEPLOYS_THREAD }}
        run: |
          TEXT="🟥 PROD · 🔴 <b>Deploy XATO</b>
          📦 ${{ github.repository }} · ${{ github.ref_name }}
          🔖 <code>${GITHUB_SHA::7}</code>
          👤 ${{ github.actor }}
          🔗 <a href=\"${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}\">Pipeline</a>"
          curl -s -X POST "https://api.telegram.org/bot${TG_TOKEN}/sendMessage" \
            -d chat_id="${TG_CHAT_ID}" -d message_thread_id="${TG_THREAD}" \
            -d parse_mode=HTML --data-urlencode text="${TEXT}"
