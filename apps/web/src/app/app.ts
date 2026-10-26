import { Component, signal } from '@angular/core';

@Component({
  selector: 'app-root',
  imports: [],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  protected readonly title = signal('SpaceMind');
  protected readonly phase = signal('P0');
  protected readonly angularVersion = '21';
}
