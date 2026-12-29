/** @jest-environment jsdom */
// @vitest-environment jsdom
import React from 'react';
import { cleanup, render,screen,fireEvent,waitFor } from '@testing-library/react';
import { ApprovedProductVideoPanel } from '../src/components/core/ApprovedProductVideoPanel';
import type { ApprovedProductVideo } from '../src/services/approvedProductVideos';
const first:ApprovedProductVideo={url:'https://res.cloudinary.com/test/video/upload/v1/a.mp4',validationStatus:'approved',mimeType:'video/mp4'};
const variant:ApprovedProductVideo={...first,url:'https://res.cloudinary.com/test/video/upload/v1/b.mp4',variantKeys:['red']};
afterEach(cleanup);
describe('product video display',()=>{
  it('reads fresh authority on click, never autoplay, supports native playback controls and close',async()=>{
    let checks=0;
    const {container}=render(<ApprovedProductVideoPanel videos={[first]} verify={async()=>{checks++;return [first];}}/>);
    expect(container.querySelector('video')).toBeNull();
    expect(checks).toBe(0);
    fireEvent.click(screen.getByRole('button',{name:'Voir la vidéo'}));
    await waitFor(()=>expect(container.querySelector('video')).not.toBeNull());
    const player=container.querySelector('video')!;
    expect(player.autoplay).toBe(false);
    expect(player.controls).toBe(true);
    expect(player.preload).toBe('none');
    expect(player.querySelector('source')?.getAttribute('src')).toBe(first.url);
    expect(checks).toBe(1);
    fireEvent.click(screen.getByRole('button',{name:'Fermer la vidéo'}));
    expect(container.querySelector('video')).toBeNull();
  });
  it('never attaches revoked video even if previously listed',async()=>{
    const {container}=render(<ApprovedProductVideoPanel videos={[first]} verify={async()=>[]}/>);
    fireEvent.click(screen.getByRole('button',{name:'Voir la vidéo'}));
    await waitFor(()=>expect(screen.getByRole('alert').textContent).toContain('plus disponible'));
    expect(container.querySelector('video')).toBeNull();
  });
  it('variant-only video disappears when a different variant is selected',async()=>{
    const verify=async()=>[variant];
    const {container,rerender}=render(<ApprovedProductVideoPanel videos={[variant]} selectedVariantKey="red" verify={verify}/>);
    fireEvent.click(screen.getByRole('button',{name:'Voir la vidéo'}));
    await waitFor(()=>expect(container.querySelector('video')).not.toBeNull());
    rerender(<ApprovedProductVideoPanel videos={[variant]} selectedVariantKey="blue" verify={verify}/>);
    expect(container.querySelector('video')).toBeNull();
    expect(screen.getByText(/Aucune vidéo approuvée/)).toBeTruthy();
  });
});
