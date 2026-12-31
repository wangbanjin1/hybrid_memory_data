import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { existsSync, readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { resolve } from 'node:path'

export default defineConfig({
  plugins: [react(), tailwindcss(), {
    name: 'routing-context-snapshot',
    apply: 'build',
    generateBundle() {
      // Older local servers serve the SPA assets before the API is upgraded.
      const root = resolve(__dirname, '..')
      const config = resolve(root, 'configs/routing_context.json')
      if (!existsSync(config)) return
      function loadBatch(file:string) {
        const { batch_id: batch } = JSON.parse(readFileSync(file, 'utf8'))
        if (!/^batch_\d{8}_\d{6}$/.test(batch)) throw Error('Invalid routing batch')
        const folder = resolve(root, 'data/routing_context', batch)
        const content = readFileSync(resolve(folder, 'samples.jsonl'))
        const manifest = JSON.parse(readFileSync(resolve(folder, 'manifest.json'), 'utf8'))
        if (createHash('sha256').update(content).digest('hex') !== manifest.samples_hash) throw Error('Invalid routing snapshot')
        const rows = content.toString('utf8').trim().split(/\r?\n/).map(line => JSON.parse(line))
        return {batch,manifest,rows}
      }
      const {batch:first,manifest,rows}=loadBatch(config)
      const increment=resolve(root,'configs/routing_context_increment.json')
      let batch=first
      if(existsSync(increment)){
        const next=loadBatch(increment)
        if(next.manifest.parent!==first || next.manifest.source_hash!==manifest.source_hash) throw Error('Invalid routing parent')
        batch=next.batch
        rows.push(...next.rows)
      }
      this.emitFile({ type:'asset', fileName:'assets/routing-context.json', source:JSON.stringify({batch,source_batch:manifest.source_batch,initial_count:manifest.total,rows}) })
    }
  }],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
})
